#!/usr/bin/env python3
"""related_pack.py: keep every item in a work pack linked to every other item.

A pack list is a `related.md` next to the material. Each item is one line:

    - [Title](link) <!-- src: repo/relative/file.md -->

Markers after the link (all optional):
    src: <repo path>   a repo file (.md/.html) that must carry a Related material section
    gdoc: <id>         a Google Doc (checked with --remote: its links are read via the Docs API)
    drive: <id>        a Drive file (video, PDF); --remote checks its description
    sheet: <id>        a Google Sheet; --remote checks a "Related material" tab

Items under a heading containing "Shared" are web links. Items under "Local" are
repo or local paths. Shared items list only the other shared items (a local path
does not open for anyone else). Local items list every other item.

Commands:
    check <related.md> [--remote --account work]   exit 1 when a link is missing
    block <related.md> --for <src path> [--format md|html]   print the section to paste
    apply <related.md>   write or refresh the Related material section in every src file
"""
import argparse
import html
import os
import re
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
ITEM = re.compile(r'^\s*-\s*\[(?P<title>[^\]]+)\]\((?P<link>[^)]+)\)\s*(?:<!--\s*(?P<kind>src|gdoc|drive|sheet):\s*(?P<ref>\S+)\s*-->)?')
MD_START, MD_END = '<!-- related:start -->', '<!-- related:end -->'

def parse(path):
    items, shared = [], None
    for line in open(path, encoding='utf-8'):
        if line.startswith('## '):
            low = line.lower()
            shared = True if 'shared' in low else False if 'local' in low else shared
            continue
        m = ITEM.match(line)
        if m:
            items.append({**m.groupdict(), 'shared': bool(shared)})
    return items

def wanted(items, me):
    return [i for i in items if i is not me and (i['shared'] or not me['shared'])]

def render(items, me, fmt):
    others = wanted(items, me)
    if fmt == 'html':
        lis = ''.join(f'<li><a href="{html.escape(i["link"])}">{html.escape(i["title"])}</a></li>' for i in others)
        return f'{MD_START}<section class="related" style="max-width:960px;margin:32px auto;padding:16px 24px;font:15px/1.6 system-ui,sans-serif"><h2>Related material</h2><ul>{lis}</ul></section>{MD_END}'
    lines = '\n'.join(f'- [{i["title"]}]({i["link"]})' for i in others)
    return f'{MD_START}\n## Related material\n\n{lines}\n{MD_END}'

def remote_text(item, account):
    sys.path.insert(0, os.path.join(REPO, '.agent', 'skills', 'gdoc-surgical'))
    from gdoc_surgical import authenticate  # noqa: E402
    from googleapiclient.discovery import build  # noqa: E402
    creds = authenticate(account)
    if item['kind'] == 'gdoc':
        doc = build('docs', 'v1', credentials=creds).documents().get(documentId=item['ref']).execute()
        out = []

        def walk(content):
            for el in content:
                for r in el.get('paragraph', {}).get('elements', []):
                    out.append(r.get('textRun', {}).get('textStyle', {}).get('link', {}).get('url', ''))
                for row in el.get('table', {}).get('tableRows', []):
                    for cell in row.get('tableCells', []):
                        walk(cell.get('content', []))
        walk(doc.get('body', {}).get('content', []))
        return ' '.join(out)
    if item['kind'] == 'drive':
        f = build('drive', 'v3', credentials=creds).files().get(fileId=item['ref'], fields='description').execute()
        return f.get('description', '')
    if item['kind'] == 'sheet':
        try:
            v = build('sheets', 'v4', credentials=creds).spreadsheets().values().get(
                spreadsheetId=item['ref'], range="'Related material'!A1:C50", valueRenderOption='FORMULA').execute()
        except Exception:
            return ''
        return ' '.join(' '.join(r) for r in v.get('values', []))
    return ''

def key(link):
    m = re.search(r'/d/([A-Za-z0-9_-]{20,})', link)
    return m.group(1) if m else link

def cmd_check(args):
    items, bad = parse(args.pack), 0
    for me in items:
        if me['kind'] == 'src':
            p = os.path.join(REPO, me['ref'])
            if not os.path.exists(p):
                print(f'MISSING FILE  {me["ref"]}'); bad += 1; continue
            text = open(p, encoding='utf-8').read()
        elif me['kind'] in ('gdoc', 'drive', 'sheet') and args.remote:
            text = remote_text(me, args.account)
        else:
            continue
        missing = [i['title'] for i in wanted(items, me) if key(i['link']) not in text]
        for t in missing:
            print(f'NO LINK  {me["title"]}  ->  {t}')
        bad += len(missing)
    print('OK: every checked item links the rest of the pack.' if not bad else f'{bad} missing link(s).')
    return 1 if bad else 0

def cmd_block(args):
    items = parse(args.pack)
    me = next((i for i in items if i['ref'] == args.for_), None)
    if not me:
        sys.exit(f'{args.for_} is not in {args.pack}')
    print(render(items, me, args.format))

def cmd_apply(args):
    items = parse(args.pack)
    for me in items:
        if me['kind'] != 'src':
            continue
        p = os.path.join(REPO, me['ref'])
        text = open(p, encoding='utf-8').read()
        block = render(items, me, 'html' if p.endswith('.html') else 'md')
        if MD_START in text and MD_END in text:
            text = re.sub(re.escape(MD_START) + r'.*?' + re.escape(MD_END), lambda _: block, text, flags=re.S)
        elif p.endswith('.html') and '</body>' in text:
            text = text.replace('</body>', block + '\n</body>', 1)
        else:
            text = text.rstrip('\n') + '\n\n' + block + '\n'
        open(p, 'w', encoding='utf-8', newline='\n').write(text)
        print(f'updated  {me["ref"]}')

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('check'); c.add_argument('pack'); c.add_argument('--remote', action='store_true'); c.add_argument('--account', default='work')
    b = sub.add_parser('block'); b.add_argument('pack'); b.add_argument('--for', dest='for_', required=True); b.add_argument('--format', default='md', choices=['md', 'html'])
    a = sub.add_parser('apply'); a.add_argument('pack')
    args = ap.parse_args()
    sys.exit({'check': cmd_check, 'block': cmd_block, 'apply': cmd_apply}[args.cmd](args) or 0)

if __name__ == '__main__':
    main()
