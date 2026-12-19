#!/usr/bin/env python3
"""
Google Docs Writer Skill
Converts markdown to a clean .docx and uploads to Google Drive.

Rules:
- No em-dashes (—) — replaced with commas
- No double-dashes (--) — replaced with commas
- Numbered lists always on separate lines
- Bullet lists always on separate lines
"""

import os, sys, re, argparse, tempfile

SKILL_DIR        = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT        = os.path.abspath(os.path.join(SKILL_DIR, '..', '..', '..', '..'))
SKILLS_DIR       = os.path.join(REPO_ROOT, '.agent', 'skills')


def _primary_account():
    """'work' if work-drive-connector exists, else the one other *-drive-connector that is not
    personal or secondary (a workspace names its own), else 'work'."""
    if os.path.isdir(os.path.join(SKILLS_DIR, 'work-drive-connector')):
        return 'work'
    others = sorted(d[:-len('-drive-connector')] for d in os.listdir(SKILLS_DIR)
                    if d.endswith('-drive-connector')
                    and d[:-len('-drive-connector')] not in ('work', 'personal', 'google', 'secondary'))
    return others[0] if len(others) == 1 else 'work'


PRIMARY_ACCOUNT  = _primary_account()
DEFAULT_CRED_DIR = os.path.join(SKILLS_DIR, PRIMARY_ACCOUNT + '-drive-connector')
SCOPES           = ['https://www.googleapis.com/auth/drive']

sys.path.insert(0, os.path.join(REPO_ROOT, '.agent', 'scripts'))
from file_utils import assert_drive_result, apply_visibility  # Drive Operation Verification (CLAUDE.md)

def authenticate(cred_dir=None):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    token_file = os.path.join(cred_dir or DEFAULT_CRED_DIR, 'token.json')
    creds = None
    if os.path.exists(token_file):
        creds = Credentials.from_authorized_user_file(token_file, SCOPES)
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            print(f"Error: Cannot authenticate. Token not found or expired: {token_file}")
            sys.exit(1)
    return creds


# ─── Text sanitiser ───────────────────────────────────────────────────────────
def sanitise(text, edges=True):
    """Remove em-dashes and double-dashes, replace with comma+space.

    `edges` trims a leading comma left behind by that replacement. It must be
    False when sanitising a fragment of a line rather than a whole line: since
    add_formatted_run started splitting on links, the text after a link often
    legitimately begins ", and ...", and trimming it produced "MOMand Teammate".
    """
    # Em-dash with spaces around it
    text = re.sub(r'\s*—\s*', ', ', text)
    # Double-dash with spaces (avoid hitting table separator rows like |---|)
    text = re.sub(r'(?<!\|)\s*--\s*(?!\|)', ', ', text)
    # Clean up double commas or leading/trailing comma artifacts
    text = re.sub(r',\s*,', ',', text)
    if edges:
        text = re.sub(r'^,\s*', '', text)
    return text


# ─── Inline formatter (bold, italic) ──────────────────────────────────────────
def sanitise_frag(text):
    """sanitise() for a fragment of a line: keeps a leading comma."""
    return sanitise(text, edges=False)


def _add_hyperlink(para, url, text):
    """Insert a real clickable hyperlink run, blue and underlined.

    python-docx has no hyperlink API, so the w:hyperlink element is built by
    hand against an external relationship. Without this, add_formatted_run
    wrote "[label](https://...)" as literal characters, which is how the
    seller-portal PRD reached Drive with every link unclickable.
    Added 8 Sep 2026.
    """
    from docx.oxml.shared import OxmlElement, qn
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    from docx.shared import RGBColor

    r_id = para.part.relate_to(url, RT.HYPERLINK, is_external=True)
    link = OxmlElement('w:hyperlink')
    link.set(qn('r:id'), r_id)

    run = OxmlElement('w:r')
    rPr = OxmlElement('w:rPr')
    color = OxmlElement('w:color')
    color.set(qn('w:val'), '1155CC')          # Google Docs link blue
    rPr.append(color)
    underline = OxmlElement('w:u')
    underline.set(qn('w:val'), 'single')
    rPr.append(underline)
    run.append(rPr)

    t = OxmlElement('w:t')
    t.text = text
    t.set(qn('xml:space'), 'preserve')
    run.append(t)
    link.append(run)
    para._p.append(link)


# [label](url) | `code` | **bold** | *italic* | plain
INLINE_RE = re.compile(
    r'\[([^\]]+)\]\(([^)\s]+)\)'      # 1 label, 2 url
    r'|`([^`]+)`'                        # 3 inline code
    r'|\*\*([^*]+)\*\*'                 # 4 bold
    r'|\*([^*]+)\*'                      # 5 italic
)


def add_formatted_run(para, text):
    """Parse links, `code`, **bold**, *italic* and plain text into docx runs."""
    from docx.shared import Pt, RGBColor

    pos = 0
    for m in INLINE_RE.finditer(text):
        if m.start() > pos:
            para.add_run(sanitise_frag(text[pos:m.start()]))
        label, url, code, bold, italic = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        if url is not None:
            # Strip inline markup inside a link label; a run cannot nest.
            clean = re.sub(r'[`*]', '', label)
            _add_hyperlink(para, url, sanitise_frag(clean))
        elif code is not None:
            run = para.add_run(code)          # never sanitise a code span
            run.font.name = 'Consolas'
            run.font.size = Pt(10)
        elif bold is not None:
            run = para.add_run(sanitise_frag(bold))
            run.bold = True
        else:
            run = para.add_run(sanitise_frag(italic))
            run.italic = True
        pos = m.end()
    if pos < len(text):
        para.add_run(sanitise_frag(text[pos:]))


# ─── Table parser ─────────────────────────────────────────────────────────────
def is_table_row(line):
    return line.strip().startswith('|') and line.strip().endswith('|')

def is_separator_row(line):
    return bool(re.match(r'^\|[\s\-\|:]+\|$', line.strip()))

def parse_table_row(line):
    cells = line.strip().strip('|').split('|')
    return [c.strip() for c in cells]


# ─── Markdown → docx ──────────────────────────────────────────────────────────
# ─── Publish-time link hygiene ────────────────────────────────────────────────
LOCAL_HOST_RE = re.compile(
    r'\[([^\]]*)\]\(\s*(?:https?://(?:localhost|127\.0\.0\.1)(?::\d+)?|file://)[^)]*\)'
)
BARE_LOCAL_HOST_RE = re.compile(
    r'<?(?:https?://(?:localhost|127\.0\.0\.1)(?::\d+)?|file://)[^\s)>\]]*>?'
)


def strip_local_only_links(md):
    """Drop links that only resolve on the owner's machine, keep their text.

    Ledger ids are written as [`WAIT-0274`](http://localhost:3737/#find/WAIT-0274)
    so the owner can open the record's card. That URL is dead for every other reader,
    and CLAUDE.md is explicit that dashboard links do not travel to anything
    leaving the machine. A published Google Doc read by colleagues is
    exactly that case, so the link comes off here rather than out of the source
    file, which the owner still reads locally.

    Added 8 Sep 2026, after the seller-portal PRD went to Drive carrying
    26 localhost links.
    """
    md = LOCAL_HOST_RE.sub(lambda m: m.group(1), md)
    md = BARE_LOCAL_HOST_RE.sub('', md)
    return md


def _new_list_num(doc, kind):
    """Create a fresh numbering instance so every list block restarts at 1.

    kind 'num': 1. / a. / bullet; kind 'bullet': bullet / hollow bullet / square.
    Before 1 Dec 2026 every numbered block shared the 'List Number' style, so a
    second list in the Doc continued at 3, 4, 5 instead of restarting at 1.
    """
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    numbering = doc.part.numbering_part.element
    aid = max([int(a.get(qn('w:abstractNumId'))) for a in numbering.findall(qn('w:abstractNum'))] + [0]) + 1
    nid = max([int(n.get(qn('w:numId'))) for n in numbering.findall(qn('w:num'))] + [0]) + 1
    absn = OxmlElement('w:abstractNum')
    absn.set(qn('w:abstractNumId'), str(aid))
    mlt = OxmlElement('w:multiLevelType')
    mlt.set(qn('w:val'), 'hybridMultilevel')
    absn.append(mlt)
    fmts = ([('decimal', '%1.'), ('lowerLetter', '%2.'), ('bullet', '•')] if kind == 'num'
            else [('bullet', '•'), ('bullet', '◦'), ('bullet', '▪')])
    for lvl, (fmt, txt) in enumerate(fmts):
        el = OxmlElement('w:lvl')
        el.set(qn('w:ilvl'), str(lvl))
        for tag, val in (('w:start', '1'), ('w:numFmt', fmt), ('w:lvlText', txt), ('w:lvlJc', 'left')):
            sub = OxmlElement(tag)
            sub.set(qn('w:val'), val)
            el.append(sub)
        ppr = OxmlElement('w:pPr')
        ind = OxmlElement('w:ind')
        ind.set(qn('w:left'), str(720 * (lvl + 1)))
        ind.set(qn('w:hanging'), '360')
        ppr.append(ind)
        el.append(ppr)
        absn.append(el)
    first_num = numbering.find(qn('w:num'))
    if first_num is not None:
        first_num.addprevious(absn)
    else:
        numbering.append(absn)
    num = OxmlElement('w:num')
    num.set(qn('w:numId'), str(nid))
    ref = OxmlElement('w:abstractNumId')
    ref.set(qn('w:val'), str(aid))
    num.append(ref)
    numbering.append(num)
    return nid


def _set_list_level(para, nid, ilvl):
    numPr = para._p.get_or_add_pPr().get_or_add_numPr()
    numPr.get_or_add_ilvl().val = ilvl
    numPr.get_or_add_numId().val = nid


_LIST_ITEM = re.compile(r'^(\s*)(\d+\.|[a-z]\.|[-*])\s+')


def _list_level(line):
    indent = len(line) - len(line.lstrip(' '))
    return 0 if indent < 2 else (1 if indent < 5 else 2)


def md_to_docx(md_path, title=None):
    from docx import Document
    from docx.shared import Pt, RGBColor, Inches
    from docx.oxml.ns import qn
    from docx.oxml import OxmlElement
    from docx.enum.text import WD_ALIGN_PARAGRAPH

    doc = Document()

    # ── Page margins ──
    for section in doc.sections:
        section.top_margin    = Inches(1)
        section.bottom_margin = Inches(1)
        section.left_margin   = Inches(1.1)
        section.right_margin  = Inches(1.1)

    # ── Default style ──
    style = doc.styles['Normal']
    style.font.name = 'Calibri'
    style.font.size = Pt(11)
    for s_name in ['Heading 1', 'Heading 2', 'Heading 3']:
        s = doc.styles[s_name]
        s.font.name = 'Calibri'

    with open(md_path, 'r', encoding='utf-8') as f:
        raw = f.read()

    raw = strip_local_only_links(raw)

    lines = raw.split('\n')
    i = 0

    def set_para_spacing(para, before=0, after=6):
        from docx.shared import Pt
        para.paragraph_format.space_before = Pt(before)
        para.paragraph_format.space_after  = Pt(after)

    while i < len(lines):
        line = lines[i]

        # ── Blank line ──
        if line.strip() == '':
            i += 1
            continue

        # ── Standalone image: ![alt](path) ──
        # Added 8 Sep 2026. Without this an image line landed in the Doc as
        # literal markdown, so a diagram-heavy PRD published with no diagrams.
        # The Drive token carries only the drive scope, so the Docs API insert
        # path is unavailable; embedding at the docx stage is what works.
        m_img = re.match(r'^!\[([^\]]*)\]\(([^)]+)\)\s*$', line.strip())
        if m_img:
            from urllib.parse import unquote
            alt, src = m_img.group(1), unquote(m_img.group(2))
            if not os.path.isabs(src):
                src = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(md_path)), src))
            if os.path.exists(src):
                usable_in = (doc.sections[0].page_width
                             - doc.sections[0].left_margin
                             - doc.sections[0].right_margin) / 914400.0
                try:
                    from PIL import Image as _PILImage
                    with _PILImage.open(src) as im:
                        px_w, px_h = im.size
                except Exception:
                    px_w = px_h = 0
                p_img = doc.add_paragraph()
                p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                set_para_spacing(p_img, before=6, after=2)
                run = p_img.add_run()
                # Cap height so a tall diagram still fits one page-ish, and
                # cap width to the usable text column.
                max_h_in = 8.0
                w_in = usable_in
                if px_w and px_h:
                    h_in = w_in * px_h / float(px_w)
                    if h_in > max_h_in:
                        run.add_picture(src, height=Inches(max_h_in))
                    else:
                        run.add_picture(src, width=Inches(w_in))
                else:
                    run.add_picture(src, width=Inches(w_in))
                if alt:
                    cap = doc.add_paragraph()
                    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    set_para_spacing(cap, before=0, after=8)
                    crun = cap.add_run(sanitise(alt))
                    crun.italic = True
                    crun.font.size = Pt(9)
                    crun.font.color.rgb = RGBColor(0x66, 0x66, 0x66)
            else:
                p_img = doc.add_paragraph()
                set_para_spacing(p_img)
                miss = p_img.add_run('[image not found: %s]' % src)
                miss.italic = True
            i += 1
            continue

        # ── Horizontal rule ──
        if re.match(r'^-{3,}$', line.strip()):
            p = doc.add_paragraph()
            set_para_spacing(p, before=4, after=4)
            from docx.oxml import OxmlElement
            pPr = p._p.get_or_add_pPr()
            pb = OxmlElement('w:pBdr')
            bottom = OxmlElement('w:bottom')
            bottom.set(qn('w:val'), 'single')
            bottom.set(qn('w:sz'), '6')
            bottom.set(qn('w:space'), '1')
            bottom.set(qn('w:color'), 'CCCCCC')
            pb.append(bottom)
            pPr.append(pb)
            i += 1
            continue

        # ── Headings ──
        h_match = re.match(r'^(#{1,3})\s+(.*)', line)
        if h_match:
            level  = len(h_match.group(1))
            text   = sanitise(h_match.group(2).strip())
            # Strip bold markers from heading text
            text   = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)
            h_name = f'Heading {level}'
            p = doc.add_heading(text, level=level)
            set_para_spacing(p, before=16 if level == 1 else 12, after=6)
            i += 1
            continue

        # ── Table ──
        if is_table_row(line):
            table_lines = []
            while i < len(lines) and is_table_row(lines[i]):
                if not is_separator_row(lines[i]):
                    table_lines.append(parse_table_row(lines[i]))
                i += 1
            if not table_lines:
                continue
            num_cols = len(table_lines[0])
            tbl = doc.add_table(rows=len(table_lines), cols=num_cols)
            tbl.style = 'Table Grid'
            for r_idx, row_data in enumerate(table_lines):
                row = tbl.rows[r_idx]
                for c_idx, cell_text in enumerate(row_data[:num_cols]):
                    cell = row.cells[c_idx]
                    cell.text = ''
                    p = cell.paragraphs[0]
                    add_formatted_run(p, sanitise(cell_text))
                    if r_idx == 0:
                        for run in p.runs:
                            run.bold = True
                        # Header row shading
                        tc = cell._tc
                        tcPr = tc.get_or_add_tcPr()
                        shd = OxmlElement('w:shd')
                        shd.set(qn('w:val'), 'clear')
                        shd.set(qn('w:color'), 'auto')
                        shd.set(qn('w:fill'), 'F0F0F0')
                        tcPr.append(shd)
            # Spacing after table
            p = doc.add_paragraph()
            set_para_spacing(p, before=0, after=4)
            continue

        # ── Blockquote ──
        if line.strip().startswith('>'):
            text = sanitise(line.strip().lstrip('>').strip())
            p = doc.add_paragraph()
            p.style = doc.styles['Normal']
            set_para_spacing(p, before=4, after=4)
            p.paragraph_format.left_indent = Inches(0.35)
            run = p.add_run(text)
            run.italic = True
            run.font.color.rgb = RGBColor(0x44, 0x44, 0x44)
            i += 1
            continue

        # ── Numbered list (restarts at 1; indented "a." or "-" lines nest) ──
        if re.match(r'^\d+\.\s', line.lstrip(' ')) and _list_level(line) == 0:
            nid = _new_list_num(doc, 'num')
            while i < len(lines) and _LIST_ITEM.match(lines[i]) and (
                    _list_level(lines[i]) > 0 or re.match(r'^\d+\.\s', lines[i])):
                text = sanitise(_LIST_ITEM.sub('', lines[i], count=1))
                p = doc.add_paragraph(style='List Paragraph')
                _set_list_level(p, nid, _list_level(lines[i]))
                add_formatted_run(p, text)
                set_para_spacing(p, before=2, after=2)
                i += 1
            # Extra spacing after list block
            p = doc.add_paragraph()
            set_para_spacing(p, before=0, after=2)
            continue

        # ── Bullet list ──
        if re.match(r'^\s*[-*]\s', line):
            nid = _new_list_num(doc, 'bullet')
            while i < len(lines) and re.match(r'^\s*[-*]\s', lines[i]):
                text = sanitise(re.sub(r'^\s*[-*]\s+', '', lines[i]))
                p = doc.add_paragraph(style='List Paragraph')
                _set_list_level(p, nid, _list_level(lines[i]))
                add_formatted_run(p, text)
                set_para_spacing(p, before=2, after=2)
                i += 1
            p = doc.add_paragraph()
            set_para_spacing(p, before=0, after=2)
            continue

        # ── Regular paragraph ──
        text = sanitise(line)
        p = doc.add_paragraph()
        p.style = doc.styles['Normal']
        set_para_spacing(p, before=0, after=8)
        add_formatted_run(p, text)
        i += 1

    # ── Save ──
    fd, out_path = tempfile.mkstemp(suffix='.docx')
    os.close(fd)
    doc.save(out_path)
    return out_path


# ─── Drive upload / update ────────────────────────────────────────────────────
def _format_pass(file_id, cred_dir, label):
    """Pageless plus content-aware column widths, on the Doc this writer just made.

    A .docx upload converts with Word's table widths, which is the cramped look the owner keeps
    seeing. Never raises: the doc already exists by the time this runs.
    """
    if os.environ.get('GDOC_FORMAT_PASS_DISABLE') == '1':
        return
    account = PRIMARY_ACCOUNT
    for name in ('personal-drive-connector', 'google-drive-connector', 'secondary-drive-connector'):
        if cred_dir and name in str(cred_dir):
            account = 'secondary' if name.startswith('secondary') else 'personal'
    try:
        repo = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
        sys.path.insert(0, os.path.join(repo, '.agent', 'skills', 'gdocs-create'))
        from format_pass import auto_format
        auto_format(file_id, account, label=label)
    except Exception as e:
        print(f"[format_pass] skipped ({type(e).__name__}: {e})")


def drive_upload(docx_path, title, share=False, cred_dir=None, parent_id=None):
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds   = authenticate(cred_dir)
    service = build('drive', 'v3', credentials=creds)

    mime_docx  = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    mime_gdoc  = 'application/vnd.google-apps.document'
    metadata   = {'name': title, 'mimeType': mime_gdoc}
    if parent_id:
        metadata['parents'] = [parent_id]
    media      = MediaFileUpload(docx_path, mimetype=mime_docx)

    file = service.files().create(
        body=metadata, media_body=media, fields='id, webViewLink'
    ).execute()
    file_id = assert_drive_result(file, 'gdocs_writer upload')
    link    = file.get('webViewLink')
    _format_pass(file_id, cred_dir, 'upload')

    # Sharing: domain by default, public only when explicitly asked.
    # Until 8 Sep 2026 this block published every upload to anyone-with-link
    # unconditionally, which is the landmine apply_visibility exists to close
    # (CLAUDE.md, Google Workspace). A seller-portal PRD was found
    # publicly commentable because of it. `share` now means "publish", not
    # "share at all", and it defaults to False at the CLI.
    apply_visibility(service, file_id, 'public' if share else 'domain')

    return file_id, link


def assert_doc_not_ahead(service, file_id, md_path):
    """Refuse a whole-file overwrite when the Doc changed after the local mirror.

    `update` replaces the entire document. If somebody edited the Doc since the
    mirror was last written, that edit is destroyed with no warning. On 4 Sep
    2026 this silently deleted the owner's own additions to a seller-portal
    PRD; they were only recoverable because Drive kept revision 188.
    The version guard does not catch it: that reads the revision table, not the
    body, so a Doc edited without bumping its version looks untouched.

    Override with GDOCS_ALLOW_STALE_OVERWRITE=1 once the Doc has been read.
    """
    import datetime, os
    if os.environ.get('GDOCS_ALLOW_STALE_OVERWRITE') == '1':
        return
    try:
        meta = service.files().get(
            fileId=file_id,
            fields='modifiedTime,lastModifyingUser(displayName)').execute()
    except Exception:
        return  # never block a write on a failed preflight
    doc_ts = datetime.datetime.strptime(
        meta['modifiedTime'], '%Y-%m-%dT%H:%M:%S.%fZ').replace(
        tzinfo=datetime.timezone.utc).timestamp()
    mirror_ts = os.path.getmtime(md_path)
    if doc_ts <= mirror_ts:
        return
    who = (meta.get('lastModifyingUser') or {}).get('displayName', 'someone')
    raise SystemExit(
        "\n[gdocs-writer] REFUSED: the Doc is newer than the local file.\n"
        f"  Doc last edited : {meta['modifiedTime']} by {who}\n"
        f"  Local mirror    : {datetime.datetime.utcfromtimestamp(mirror_ts).isoformat()}Z\n"
        f"  File            : {md_path}\n\n"
        "  `update` replaces the whole document, so those edits would be lost.\n"
        "  Read the Doc first and fold anything new into the local file, then\n"
        "  re-run. Recover a lost edit from Drive revision history.\n\n"
        "  Override once the Doc has been read: GDOCS_ALLOW_STALE_OVERWRITE=1\n")


def drive_update(file_id, docx_path, cred_dir=None, md_path=None):
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload

    creds   = authenticate(cred_dir)
    service = build('drive', 'v3', credentials=creds)

    if md_path:
        assert_doc_not_ahead(service, file_id, md_path)

    mime_docx = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
    media     = MediaFileUpload(docx_path, mimetype=mime_docx)

    file = service.files().update(
        fileId=file_id,
        media_body=media,
        fields='id, webViewLink'
    ).execute()
    updated_id = assert_drive_result(file, 'gdocs_writer update')
    _format_pass(updated_id, cred_dir, 'update')

    return updated_id, file.get('webViewLink')


# ─── CLI ──────────────────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description='Google Docs Writer: md → docx → Google Drive')
    sub = parser.add_subparsers(dest='command')

    up = sub.add_parser('upload', help='Upload new Google Doc')
    up.add_argument('--file',      required=True, help='Path to .md file')
    up.add_argument('--title',     help='Document title (default: filename)')
    up.add_argument('--share',     action='store_true', help='Publish to anyone with the link. Default is the work domain only')
    up.add_argument('--no-share',  action='store_true', help='Deprecated, kept so old callers do not break. Domain-only is now the default')
    up.add_argument('--cred-dir',  help='Path to folder containing token.json (default: the work connector, work-drive-connector)')
    up.add_argument('--parent-id', help='Google Drive folder ID to upload into')

    ud = sub.add_parser('update', help='Update existing Google Doc')
    ud.add_argument('--file',     required=True, help='Path to .md file')
    ud.add_argument('--id',       required=True, help='Google Doc file ID to update')
    ud.add_argument('--cred-dir', help='Path to folder containing token.json')

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    md_path = args.file
    if not os.path.exists(md_path):
        print(f"Error: file not found: {md_path}")
        sys.exit(1)

    # Derive title
    base  = os.path.splitext(os.path.basename(md_path))[0]
    title = getattr(args, 'title', None) or base.replace('_', ' ')

    print(f"[gdocs-writer] Converting {md_path} ...")
    docx_path = md_to_docx(md_path, title=title)

    cred_dir = getattr(args, 'cred_dir', None)

    if args.command == 'upload':
        share     = getattr(args, 'share', False)   # publish only when asked
        parent_id = getattr(args, 'parent_id', None)
        file_id, link = drive_upload(docx_path, title=title, share=share,
                                     cred_dir=cred_dir, parent_id=parent_id)
        print(f"[gdocs-writer] Uploaded: {title}")
        print(f"File ID: {file_id}")
        print(f"Link: {link}")

    elif args.command == 'update':
        file_id, link = drive_update(args.id, docx_path, cred_dir=cred_dir, md_path=md_path)
        print(f"[gdocs-writer] Updated: {args.id}")
        print(f"File ID: {file_id}")
        print(f"Link: {link}")

    os.unlink(docx_path)


if __name__ == '__main__':
    main()
