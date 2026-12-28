---
title: Theme Markdown styles — a scoped styles/markdown.css and GFM callouts for the Markdown file preview
status: draft
author: rnoack
created: 2026-12-28
last-audited: 2026-12-28
audited-at: b8943d23af
doc-pr: null
implementation-prs: []
tracking-issues: [61336]
supersedes: []
superseded-by: []
---

# RFC: Theme Markdown styles

**Status:** draft. Nothing built; this document changes no code. It is the design
that [#61336](https://github.com/kirodotdev/KiroCrew/issues/61336) asks for before
any code. Every claim was checked at `main` `b8943d23af`. Citations name a file and
a symbol, not a line.

## Summary

A Level 1 theme pack may ship one more file, `styles/markdown.css`. Its rules style
the rendered Markdown in the **file preview only** (the Markdown panel). The runtime
wraps every kept rule in `@scope (.mc-markdown) to (.mc-md-chrome)`, so a rule can
reach headings, lists, tables, quotes, links and callouts inside the preview, and
cannot reach the rest of the dashboard or the product's own controls drawn inside
the document. A second scoper, separate from the `overrides.css` one, keeps only
Markdown elements and a documented class list, and reuses the same declaration
denylist. Install validation in `theme_validate.py` mirrors it.

GFM alert callouts (`> [!NOTE]`, `> [!TIP]`, `> [!IMPORTANT]`, `> [!WARNING]`,
`> [!CAUTION]`) render as callouts with stable classes everywhere the shared
renderer runs, with or without a pack.

There is no new setting. Picking the theme turns it on; High Contrast suspends it.

## Motivation

### Current state

- **The only CSS a pack can ship is `styles/overrides.css`.** `_classify_theme_file`
  in `src/kiro_crew/dashboard/theme_validate.py` maps `styles/overrides.css` to
  category `overrides` at level 1; it is the only stylesheet accepted today. An
  unknown path returns `(None, 0)`, so install refuses a pack that holds
  `styles/markdown.css`.
- **The runtime scoper cannot reach Markdown.** `_selectorAllowed` in
  `website/src/hooks/themeCss.ts` keeps a selector only when it is a single compound
  on `body`, `button.primary` or one of six classes in `_ALLOWED_CLASSES`
  (`topbar`, `chat-container`, `sidebar`, `message-bubble`, `input-area`,
  `code-block`), with no combinators, ids or attribute selectors. `h1`,
  `blockquote` or `table` inside the preview are out of reach.
  `website/docs/theming-contract.md` (*Stable hooks*) records that boundary.
- **Fonts go through the manifest only.** `_overrides_font_violation` refuses a
  font token, `font` or `font-family` in `overrides.css` at install, and the runtime
  scoper drops it; `docs/system-specs/modules/themes.md` explains why (the Font
  Family preference reads `--theme-font-sans` / `--theme-font-mono`).
- **High Contrast suspends pack CSS.** `suspendThemeOverrides` in
  `website/src/hooks/useTheme.tsx` keeps the pack's scoped `<style>` out of the
  document while High Contrast is wanted.
- **Dropped rules are reported.** `applyThemeOverrides` in `useTheme.tsx` builds an
  `OverridesDropReport` from `scopeOverridesCss`, and
  `website/src/pages/settings/ThemeDroppedRulesNotice.tsx` shows it on the Display
  settings page.
- **The preview shares its renderer.** `MarkdownPanel` →
  `ContentRenderer` → `MarkdownRenderer` (`website/src/components/`). The Markdown
  is drawn in the main document; only HTML and PDF previews use an iframe
  (`FileRenderers.tsx`). `ContentRenderer` is also used by `ArtifactBody`, and
  `MarkdownRenderer` by chat replies and many panels.
- **The renderer's root has no stable class.** The root `<div>` in
  `MarkdownRenderer` carries `group`, animation classes and `MD_FLOW_ROOT_CLS`
  (Tailwind arbitrary variants from `components/markdown/typography.ts`).
- **No callout plugin.** `REMARK_BASE_PLUGINS` in
  `components/markdown/remarkBase.ts` is `remarkBoundDepth`, `remark-cjk-friendly`,
  `remark-gfm` and its CJK strikethrough companion. `[!NOTE]` stays the first line
  of a plain `<blockquote>`.
- **Authored HTML may carry classes.** `GLOBAL_ATTRS` in
  `components/markdown/sanitize.ts` keeps `class`, passed through `keepInFlow`,
  which strips only position-escaping tokens.

### Problem

People want to restyle the Markdown preview the way editor "CSS snippets" do:
heading sizes, body size and line height, link and quote colors, table borders,
callouts. Variables in `variables.json` reach the preview but restyle the whole
dashboard at once, and `overrides.css` cannot target anything inside a document.

## Goals

1. A pack can style the Markdown file preview's typography, colors, spacing,
   borders and callouts.
2. Pack CSS cannot leave the preview, cannot restyle the product's controls inside
   it, and cannot hide or overlay content.
3. Callouts render from standard GFM alert syntax with stable, documented classes.
4. A pack that does not ship the file sees no change.

## Non-goals

- Styling chat replies, artifacts or any other surface (§3 says why).
- Arbitrary user CSS outside a pack (§9, *Alternatives*).
- Changing `overrides.css` or its allowlist.
- New fonts routes beyond the manifest (§4).
- Custom callout kinds beyond the five GFM ones.

## Design

### 1. Root class and class contract

`MarkdownRenderer` gains an optional `themeScope` prop. When it is set, the root
`<div>` also carries `mc-markdown`. Only `MarkdownPanel` sets it (through a
`ContentRenderer` prop), so the class marks exactly the file preview and not an
artifact, which reaches `ContentRenderer` through `ArtifactBody`. Both scope
classes, `mc-markdown` and `mc-md-chrome`, are reserved: `keepInFlow` strips them
from authored HTML on every surface (§6, *Spoofing*), so only the renderer can
open or close the scope.

Product chrome rendered inside the document carries `mc-md-chrome` on its own root:
code-block toolbars and copy buttons, path and reference chips (`mc-md-ref-chip`),
Mermaid and Excalidraw frames and image controls. Phase 1 lists every such root
by reading the `MD_COMPONENTS` map in `MarkdownRenderer`. That class is the `@scope` lower
bound (§2), so pack rules stop at it.

The documented contract, added to `theming-contract.md` as a new *Markdown hooks*
section and treated as API like the six class hooks:

| Hook | What it is |
|---|---|
| `:scope` | the preview root (`.mc-markdown`): body size, line height, color |
| `h1`–`h6`, `p`, `a`, `strong`, `em`, `del`, `hr` | text |
| `ul`, `ol`, `li`, `input[type=checkbox]` (task lists) | lists |
| `table`, `thead`, `tbody`, `tr`, `th`, `td` | tables |
| `blockquote` | quotes that are not callouts |
| `code` (inline), `pre` (authored HTML only) | code; a fenced block is product chrome, styled through `overrides.css`'s `.code-block` |
| `img`, `figure`, `figcaption` | images |
| `.mc-callout`, `.mc-callout-note` / `-tip` / `-important` / `-warning` / `-caution` | a callout and its kind |
| `.mc-callout-title`, `.mc-callout-icon`, `.mc-callout-body` | a callout's parts |
| `.mc-md-footnotes` | the footnote list |

### 2. `styles/markdown.css` and its scoper

**File.** `styles/markdown.css`, level 1, category `markdown`, the same byte cap as
`overrides.css`, counted in the same level-1 total. A pack that ships it must
declare `formatVersion: 2`; `_THEME_FORMAT_VERSION` becomes 2 and version 1 packs
keep installing unchanged. An older build then refuses such a pack with "this pack
requires a newer version of Kiro Crew" rather than an unrecognized-file error.

**Runtime scoper.** A new `scopeMarkdownCss` in `themeCss.ts`, beside
`scopeOverridesCss`, returns the same `{ css, dropped, droppedRules }` shape. A
selector is kept when every compound in it, split on descendant, child and sibling
combinators, is one of:

- an element from the table above, optionally with classes from the table and
  single-colon pseudo-classes (`:hover`, `:first-child`, `:nth-child()`, `:not()`
  whose argument passes the same check);
- a class-only compound from the table;
- `:scope`, only as the first compound.

Refused: ids, attribute selectors other than the one task-list form, `*`, `html`,
`body`, `:root`, `:has()`, any `@scope` the pack writes, and every at-rule except
`@media` (recursed into, as today). Pseudo-elements are limited to `::before`,
`::after`, `::marker` and `::first-line`. CSS nesting resolves as it does for
`overrides.css`.

Each kept rule's body goes through `_DECL_DENY_RE` and the escape-decoded and
`image-set()` checks that `overrides.css` uses. Two declarations are refused here
on top of that, because `@scope` bounds selectors, not painting: `position` with
`fixed` or `sticky`, and any `z-index`.

The kept CSS is emitted inside one wrapper:

```css
@scope (.mc-markdown) to (.mc-md-chrome) { /* kept rules */ }
```

so `h1 { … }` in the file means "an `h1` in the preview, outside product chrome".
The wrapper is the enforced boundary; the selector allowlist keeps the contract
small and explainable.

**Install validation.** `_validate_markdown_css` in `theme_validate.py` reuses the
`overrides.css` denylist pass (`_THEME_CSS_DENY_RE`, `_THEME_CSS_FORBIDDEN`, the
viewport and `display:none` / `pointer-events:none` checks, escape decoding,
nesting depth) and adds the two declaration refusals above. It does not re-implement
the positive allowlist: as for `overrides.css`, install is the explainable
denylist and the runtime scoper is the boundary. The asset descriptor gains
`hasMarkdownCss`.

### 3. Surfaces: the file preview only

**Recommendation: file preview only.** The two other candidates were weighed:

- **Chat replies.** A reply's Markdown carries product UI that has to look like the
  product: the run-it-yourself card, blocked-link chips, credential redaction
  cards, session chips, approval code. A pack is already able to style the bubble
  (`message-bubble`); letting it restyle text inside replies makes the transcript a
  surface where content and chrome can be made to look alike. The issue does not
  ask for it.
- **Artifacts.** An artifact's look is part of what its author made, and an artifact
  can be shared. A reader's theme changing its tables or quotes is a surprise for
  the author, and artifacts that bring their own HTML styling would mix with pack
  rules.

The file preview is the user's own document in their own panel, which is exactly
what editor snippets style. Widening later is additive: set `themeScope` on one
more surface, in a PR that amends this RFC.

### 4. Fonts: keep the ban

**Recommendation: `markdown.css` refuses font tokens, `font` and `font-family`**,
with the same `_overrides_font_violation` pass. `font-size`, `font-weight`,
`font-style`, `line-height` and `letter-spacing` are allowed.

A pack's sans and mono faces already reach the preview through `--font-body` and
`--mono`, and the Font Family preference stays the one control that can return the
reader to the system face. A Markdown-only face is a real request; it belongs in
the manifest as a third font role, so the preference can still override it. That
is open question 1, not part of this design.

### 5. High Contrast, Theme Studio preview, dropped rules

- **High Contrast.** `markdown.css` lives in its own `<style>` element
  (`_MARKDOWN_ID`) and `suspendThemeOverrides` suspends it with the
  `overrides.css` element. The "paused for High Contrast" notice covers both.
- **Theme Studio preview.** `rfc-theme-studio.md` (draft) routes every preview
  through `_validate_theme_dir` and the render-time allowlist. `markdown.css` joins
  that path with no new branch: a staged preview runs the same install validation
  and the same `scopeMarkdownCss`. If Studio adds a preview canvas, it needs a
  sample document rendered with `themeScope`.
- **Dropped rules.** `OverridesDropReport` gains a `file` field (`overrides.css` or
  `markdown.css`), and `ThemeDroppedRulesNotice` lists rules per file. The console
  line names the file, as it does today.

### 6. GFM alert callouts

A new `remarkGfmAlerts` plugin joins `REMARK_BASE_PLUGINS` after `remark-gfm`. It
turns a blockquote whose first line is exactly `[!NOTE]`, `[!TIP]`,
`[!IMPORTANT]`, `[!WARNING]` or `[!CAUTION]` (case-insensitive, as GitHub
accepts) into:

```html
<div class="mc-callout mc-callout-note" role="note">
  <p class="mc-callout-title"><span class="mc-callout-icon" aria-hidden="true"></span>Note</p>
  <div class="mc-callout-body">…</div>
</div>
```

- The title is the localized kind name. The icon is a bundled glyph drawn by the
  product's default callout styles (theme variables only), which a pack can
  override.
- Any other `[!word]` stays a plain blockquote, as today.
- The plugin is in the shared list, so chat replies, artifacts and rich-text copy
  render callouts the same way; only pack styling is preview-only.
- **Spoofing.** Authored HTML can already write `class="mc-callout-warning"`
  (`GLOBAL_ATTRS` keeps `class`). That draws a box that looks like a callout,
  which is harmless: a callout is formatting, not a product signal. The two scope
  classes are different. `keepInFlow` strips `mc-markdown` and `mc-md-chrome`
  from authored HTML wherever the shared sanitizer runs. A chat reply, an artifact
  or a relayed channel message therefore cannot open its own `.mc-markdown` root
  and pull pack rules onto a surface §3 excludes. A previewed document cannot mark
  its own content as product chrome to escape pack styling.
- **Channels that cannot render callouts.** The Markdown source is unchanged; the
  plugin is render-side only. A channel that receives the text shows what its own
  renderer makes of it, normally a quote whose first line is `[!NOTE]`, which still
  reads. Plain-text copy keeps the source. No channel code changes.

### 7. Where the rules live

| Rule | Code | Doc |
|---|---|---|
| file category, level, cap, format version | `theme_validate.py` | `themes.md` tier table |
| install denylist | `_validate_markdown_css` | `theming-contract.md` *Markdown hooks* |
| runtime allowlist and `@scope` wrapper | `scopeMarkdownCss` | `theming-contract.md` *Markdown hooks* |
| class contract | `MarkdownRenderer`, `remarkGfmAlerts` | `theming-contract.md` *Markdown hooks* |
| authoring guide | — | the `theme-pack-authoring` skill |

## Migration plan

**Phase 1 — callouts and hooks, no pack file.** `remarkGfmAlerts` with default
styles; `themeScope` and `mc-markdown` on the preview root; `mc-md-chrome` on
in-document chrome; `keepInFlow` strips `mc-markdown` and `mc-md-chrome`; the class contract in
`theming-contract.md` marked "styled by packs once `styles/markdown.css` ships".
Exit criteria: each of the five alert kinds renders with its classes in the
preview, a chat reply and an artifact; `[!FOO]` stays a blockquote; only the
preview root carries `mc-markdown`; authored `class="mc-markdown"` and
`class="mc-md-chrome"` are removed in the preview, a chat reply and an artifact.

**Phase 2 — `styles/markdown.css`.** Install category, format version 2, install
validation, `scopeMarkdownCss` with the `@scope` wrapper, its own `<style>`
element, High Contrast suspension, per-file dropped-rule report, docs and the
authoring skill. Exit criteria: a fixture pack's `h1` rule changes the preview and
no chat reply, including a reply whose authored HTML writes
`<div class="mc-markdown">`; a rule on `.mc-md-ref-chip a`, `body`, `#app-root` or
`[data-auth]` is dropped and listed; `position: fixed` and `z-index` are refused at
install and dropped at runtime; turning on High Contrast removes the element; a
version 1 pack with the file is refused with the version message; a version 1
pack without it installs unchanged.

Phase 2 depends on phase 1. Phase 1 is useful alone.

## Backward compatibility

Additive. Version 1 packs and packs without the file are untouched. The root class,
chrome class and callout markup are new. A document that already used a
blockquote starting `[!NOTE]` now renders as a callout, which matches GitHub. An
older build refuses a version 2 pack with a clear message.

## Security considerations

- **Containment is structural.** `@scope (.mc-markdown) to (.mc-md-chrome)` is
  applied by the runtime, not by the pack; a pack cannot write its own `@scope`.
  Content cannot place either bound, because `keepInFlow` strips both classes from
  authored HTML on every surface. So no rule can match outside the preview or
  inside product chrome.
- **No overlay or hiding.** The existing viewport, `display:none` and
  `pointer-events:none` refusals apply, plus `position: fixed|sticky` and
  `z-index`. A rule cannot draw over the panel's own controls, which sit outside
  the scope root.
- **No network.** The same denylist refuses `@import`, remote `url()`,
  `image-set()` with remote strings, `expression()`, `javascript:` and
  `-moz-binding`, raw and escape-decoded. Pack-relative `url()` is rewritten to the
  asset route, as `rewriteOverridesUrls` does.
- **Content cannot opt in or out.** `mc-markdown` and `mc-md-chrome` are
  stripped from authored HTML, so content can neither open a scope root nor
  close one.
- **Two layers, as today.** Install is a denylist with an explainable error; the
  runtime scoper is the boundary.

## Alternatives considered

- **A user-local snippet folder outside packs** (`config_dir()/snippets/*.css`).
  Rejected: it is a second, unversioned CSS surface with no level, no install
  validation step and no place in the trust model; anything it offers a pack can
  offer, and a user can make a one-file pack for their own snippet.
- **A Settings textarea.** Rejected: free text pasted into Settings is the
  easiest place to land CSS someone else wrote, with no review point; it also
  needs storage and sync that packs already have.
- **CSS variables only** (`--md-h1-size`, `--md-quote-border`, …). Kept as the
  product's own default styles read theme variables, but rejected as the pack
  contract: every new property needs a new variable, the list grows without end,
  and it still cannot style callouts or tables in any shape the product did not
  foresee.
- **Widening `overrides.css`.** Rejected: its no-combinator rule is what keeps it
  safe on the whole UI; a separate file with its own scope keeps both contracts
  simple.

## Open questions

1. **A Markdown-only font.** Add a manifest font role (for example `"reading"`)
   read by the preview root, overridable by the Font Family preference? Not needed
   for phase 1 or 2.
2. **Widening surfaces.** Should artifacts opt in later, per artifact or per
   reader? Blocked on a maintainer's call; no phase depends on it.
3. **Print and export.** `markdownPanelPrint.ts` prints the preview. Should a
   pack's `markdown.css` apply to print? This design says no, so a printout looks
   the same for every theme; a maintainer may prefer yes.
