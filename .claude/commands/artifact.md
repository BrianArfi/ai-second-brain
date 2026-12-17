---
description: Artifact - Build a self-contained HTML explainer, report or proposal you can hand to someone
argument-hint: "<what to explain, or a path to the source note>"
---

Build one HTML file that explains one thing well, and hand over its path.

Use this for an explainer, a technical response, a report, or a written proposal.
For clickable screens use `/mockup`. For slides use `/deck`. For a single diagram use `/diagram`.

## 1. Find the source before writing a word

Read the note, the meeting minutes, or the thread this is about. Never write an explainer from
memory of the conversation. Name the sources at the foot of the page so the reader can check you.

If the subject is a system, describe how it moves, not where the parts sit. A box diagram that
only names components tells the reader nothing a list would not.

## 2. One file, in the house style

Start from the shared design system: inline all of [`artifact-base.css`](../assets/artifact-base.css)
into the page `<style>`, then add page rules after it. Do not copy colours or fonts from older
artifacts; the base file is the source (design v2).

- One file. No external stylesheet, font, script, or image. Everything inline. Inline SVG for icons and charts.
- Easy on the eye: warm off-white page (`--bg`), white cards, ink `#1f2328` (never pure black on
  pure white), body 17px with line height 1.65, prose capped at 70ch, content column 1040px.
- Type: the system UI stack (`--sans`, `--display` for h1 and h2). Monospace only for codes and IDs,
  never for labels, eyebrows or navigation.
- Light, dark (`prefers-color-scheme`) and a `[data-theme]` override are all in the base file, so it
  works in a dark room and in a screen share. Keep a Light / dark button.
- Header: `.eyebrow`, an `<h1>` that states the finding (not the topic), a `.lede` with the so-what.
  A sticky `nav.toc` once the page has more than three sections.
- Show, then tell: every section that carries a number leads with a visual (KPI tile with a meter or
  sparkline, bar, stacked bar, status lanes). Tables go below the visual for people who need the rows.
- A report that asks for action puts decision cards near the top: title, one visual, recommendation,
  why, owner, decide-by date, and the question for the room.
- Status uses the `.t-good`, `.t-warn`, `.t-crit` tags, always with an icon and a word, never colour alone.
- Chart colours are the `--s1` to `--s4` tokens; `--track` is the remainder in a meter or a
  part-of-whole bar.
- Honour `prefers-reduced-motion`. Keyboard operable (chart marks get `tabindex="0"` and a tooltip on
  focus). Hover only changes colour, 150 ms `ease`.

Look at it before you hand it over: render a light and a dark screenshot (headless Chrome
`--screenshot`) and check for clipped labels and wrapping.

## 3. Verify it is actually self-contained

```
grep -nE 'https?://|@import|fetch\(|XMLHttpRequest|<img|src=' <file>.html
```

Only internal SVG references such as `url(#fxA)` are acceptable. Anything else means the page
breaks the moment it leaves this machine, which defeats the format.

## 4. Hand it over

Save it next to the material it came from, and give the user the **absolute** path. A relative
path resolves against the workspace root, not the file's folder, so it usually fails to open.

File it under a work-tree node if it belongs to tracked work (`/work-tree`).

Subject: $ARGUMENTS
