---
title: Functional requirements
owner: markbac
review_due: 2027-06-30
status: Draft
---

# Functional requirements

## Project and configuration

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-001 | techwright shall read one project file, `techwright.yml`, that describes the documents, their sources and outputs, lint policy, C4 settings, the build report and the web site. | Must | Met |
| FR-002 | techwright shall check every key of `techwright.yml` when it loads, and report an unknown key, a wrong type or a bad value as an error that names its place. | Must | Met |
| FR-003 | techwright shall find the nearest `techwright.yml` in the current folder or a parent folder, and accept another file with `--config`. | Must | Met |
| FR-004 | A document shall join any number of source files in order, each with an optional heading offset, replacement title, page break and include switch. | Must | Met |
| FR-005 | Document properties shall come from `techwright.yml`, then the first source's front matter, then its first heading, and reach every output format. | Must | Met |
| FR-006 | `techwright init` shall start a project with a working `techwright.yml` and a first document, and on request a C4 model, Word and PowerPoint templates and a web site. It shall never replace a file, and shall refuse a folder that already has a `techwright.yml`. | Should | Met |
| FR-007 | `techwright init` shall ask for its choices in a terminal, and ask nothing with `--yes` or when it is not run from a terminal. | Should | Met |
| FR-008 | `techwright migrate` shall turn legacy `createdocs` build files into one `techwright.yml`, report what has no equivalent, and never change or delete the originals. | Should | Met |
| FR-009 | The configuration shall support collections of sources and bundles of documents. | Could | Met: `collections` of source files and `bundles` of documents, built beside the documents |
| FR-010 | The configuration shall support content generators that run before the build. | Could | Met: `content.generators` with eleven built-in types and an entry point for more, run by `techwright generate`, `build` and `site` |
| FR-011 | `techwright build` shall run the generators, lint (on request), the documents and bundles, the site (on request) and a check that every output was written. It shall stop at a failed step, and record the steps in the build report. | Should | Met |
| FR-012 | `techwright check` shall find missing sources, templates and site projects and the lint errors of a project without building it. | Should | Met |
| FR-013 | The reference documentation of an API shall be generated from its OpenAPI or AsyncAPI description with the standard tools of each (Redocly and Widdershins, the AsyncAPI generator). The description shall be checked first, and the result shall be Markdown for every output and a standalone HTML page. | Should | Met |

## Writing

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-020 | techwright shall read pandoc Markdown with fenced divs, raw HTML, table captions, strikethrough, task lists, footnotes, definition lists and maths. | Must | Met |
| FR-021 | Callouts in both the `> [!NOTE]` and `> **Note:**` spellings shall become a box of their kind in every format. The kinds are note, tip, important, warning and caution. | Must | Met |
| FR-022 | `[[CAPTION:Figure]]` and `[[CAPTION:Table]]` shall caption the picture, diagram, code block or table next to them, numbered in Word. | Must | Met |
| FR-023 | `[[LANDSCAPE]]`, `[[PORTRAIT]]`, `[[STYLE:Name]]` and page break blocks shall control Word sections, styles and pages, and starting slides. | Should | Met |
| FR-024 | `[[INCLUDE:]]` and `[[INCLUDE-CODE:]]` shall include other files, `[[IF:]]` and `[[NOT:]]` shall keep text for some builds only, and `{{name}}` shall be replaced by a variable. Values shall come from `techwright.yml` or the command line. | Must | Met |
| FR-025 | A missing or circular include, an unclosed `[[IF:]]` or an undefined condition shall be an error that names the file and line. | Must | Met |
| FR-026 | Fenced blocks of Mermaid, PlantUML, Graphviz, ditaa, the blockdiag family, WaveDrom, bytefield-svg, Pikchr, railroad, WireViz, Vega and Vega-Lite shall become pictures in every output. | Must | Met |
| FR-027 | A diagram that cannot be drawn shall stop the build with the file, the line and the tool's message. `--keep-going` shall list every failure. | Must | Met |
| FR-028 | `diagrams.mermaid` in `techwright.yml` shall give every Mermaid diagram of documents, sites and posters the same Mermaid settings, under the diagram's own. | Could | Met |
| FR-029 | `[[LISTTABLE]]` followed by `\| ... \|` rows shall make a table with an optional header row and relative column widths. Its cells shall hold several paragraphs (`<br>`), bullet and numbered lists (`- `, `1. `) nested by indentation, and blocks such as diagrams and tables (`[[BLOCK:]]`). Cells shall merge across (`<`) and down (`^`), and take a colour and alignment (`{bg=RRGGBB valign=middle}`). A block may be in the file or in a file it includes. A link too long for its column shall become a reference. In Word its body rows may break across pages, only a header row shall be formatted and repeated as one, and a picture shall fit its cell. These mistakes shall be warnings that name the file and line: a wrong number of cells, an impossible merge, a marker with no rows, an undefined block. A block never closed shall be an error. | Should | Met |

## Outputs

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-040 | techwright shall build Word documents from a template: styles, a title page filled from placeholders, the body at a marker, a contents list on request. | Must | Met |
| FR-041 | techwright shall build PowerPoint decks from a template. They have a slide per heading up to a chosen level, section slides, columns, speaker notes, pictures with captions, a footer and the version. | Must | Met |
| FR-042 | techwright shall build PDF with XeLaTeX, from a built-in or a project LaTeX template. | Must | Met |
| FR-043 | techwright shall build one self-contained HTML file per document, with a project stylesheet. | Must | Met |
| FR-044 | A document with `status: Draft` shall use the `_Draft` twin of its template when one exists. | Should | Met |
| FR-045 | Output names shall follow a pattern with the document name and version, and `version: git` shall take the version from Git. | Should | Met |
| FR-046 | `techwright build` shall write a JSON report of the tools, sources, outputs with checksums, diagrams and warnings of a build, also when the build fails. | Should | Met |
| FR-047 | `techwright template` shall check, list, compare and count the styles of Word and PowerPoint templates. | Should | Met |
| FR-048 | `techwright docx` and `techwright slides` shall convert single files and folders without a `techwright.yml`. | Must | Met |
| FR-049 | Where the output numbers its headings itself, the section numbers written in headings shall be left out, so no section is numbered twice. That is a Word template with numbered heading styles, or numbered PDF and HTML sections. A setting shall force or prevent it. | Must | Met |
| FR-050 | In Word, the header row of a table from the Markdown shall show in every program, and its pictures shall be no wider than their column. The template's own tables shall keep their look. | Must | Met |

## Importing

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-060 | `techwright import` shall turn a Word document into Markdown that builds again: headings, lists, tables, code, quotes, callouts, captions, links, emphasis, pictures and properties. | Must | Met |
| FR-061 | `techwright import` shall turn a PowerPoint deck into Markdown that `techwright slides` builds into the same slides. It keeps the title slide, headings, nested bullets, columns, tables, pictures with captions, code, callouts and speaker notes. | Should | Met |
| FR-062 | What an import cannot carry over shall be counted in a warning, never dropped quietly. | Must | Met |
| FR-063 | An import shall not replace an existing Markdown file unless told to. | Must | Met |
| FR-064 | A Word table with several paragraphs or a list in a cell, merged cells or no header row shall import as a `[[LISTTABLE]]`, with its column widths. | Should | Met |

## C4 architecture

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-080 | techwright shall read Structurizr workspaces as DSL (through structurizr-cli) or JSON (directly, without Java). | Must | Met |
| FR-081 | techwright shall write Markdown chapters from a model, one per C4 level, with an element catalogue, and join them with hand-written chapters in a document. | Must | Met |
| FR-082 | techwright shall draw the views as Structurizr draws them, and fail with the view's name when one cannot be drawn. | Must | Met |
| FR-083 | `techwright c4 check` and `techwright lint` shall check a model for elements and relationships that lack the text a document needs. | Should | Met |
| FR-084 | `techwright c4 up` shall open a workspace in Structurizr Local to view and arrange its views. It shall show changes to the DSL on reload, save layouts in the project beside the DSL, and stop Local on Ctrl+C. | Should | Met |
| FR-085 | Builds shall draw views with the layouts saved in the project. | Should | Met |
| FR-086 | `techwright c4 lock` shall pin the Structurizr Local image by digest. | Could | Met |

## Linting

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-100 | `techwright lint` shall check glossary terms, wordy phrases, undefined acronyms and directives, and never treat code, links, HTML or front matter as prose. | Must | Met |
| FR-101 | Rule severities shall be set in `techwright.yml`, and a rule switched off. | Must | Met |
| FR-102 | Project structure rules shall be data: required files, line patterns, blank lines, paths, balanced markers, required captions and cross-file anchors. | Should | Met |
| FR-103 | `techwright lint` shall run markdownlint and Vale beside the built-in rules and report one list with one exit status. | Should | Met |
| FR-104 | Lint results shall be available as text, CSV, GitHub annotations, JSON and SARIF. | Should | Met, with `--output` for a file |
| FR-105 | Acronym checks shall support a required definition and a definition scope. | Could | Met: `require_definition`, `scope` (file or document) and `suggestion` |
| FR-106 | Further checks: heading-level jumps, duplicate headings, broken links, missing alt text, long headings, required sections. | Could | Met: built-in rules DOC005 to DOC013 |
| FR-107 | `techwright stats` shall count the words of prose, headings, code blocks, tables, pictures, links and lint issues of each document or file. | Could | Met |
| FR-108 | `techwright diff` shall compare two versions of documents by section (added, removed, renamed, moved, changed), between files or against a Git revision. | Could | Met |

## Web sites

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-120 | `techwright site` shall build a web site of the documents with MkDocs or Astro + Starlight, from the same sources as the other outputs. | Should | Met |
| FR-121 | `techwright site init` shall make a site project when none exists, and leave an existing one as it is. | Should | Met |
| FR-122 | techwright shall write the site navigation from the documents of `techwright.yml`. It goes in a file of its own that the site's configuration takes in, so a hand-made navigation is kept. | Should | Met |
| FR-123 | techwright shall never replace a site file it did not write, and shall remove pages whose sources are gone. | Must | Met |
| FR-124 | Site pages shall keep callouts, diagrams, pictures, captions and links between chapters. | Should | Met |
| FR-125 | One MkDocs site project shall build more than one site (`site.targets`), each from its own configuration file and to its own folder, from the same pages. | Should | Met |
| FR-126 | A document's site pages shall link the files `techwright build` made for it (`site.downloads`), copied beside the site. | Should | Met |
| FR-127 | The site navigation techwright writes shall also list pages of the user's own (`site.pages`), after the documents. | Should | Met |
| FR-128 | The site shall carry the posters `site.posters` names, each a page of its own, with a page that links them and their printed PDFs. | Could | Met |

## Posters

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-130 | `techwright poster` shall make one self-contained HTML poster from one Markdown file, with its pictures, diagrams, logo and styles inside the page. | Should | Met |
| FR-131 | A poster shall keep the proportions of A paper, portrait or landscape. It shall fit its content at the narrowest layout that holds it, and print on one page of the chosen size. | Should | Met |
| FR-132 | A poster shall draw its diagram fences in the tool container, and a diagram that cannot be drawn shall be shown as code with a warning, without stopping the poster. | Should | Met |
| FR-133 | The colours, fonts, block palette and logo of a poster shall come from a theme: a built-in one, or a theme file that changes a built-in one. The theme shall be chosen on the command line, in the front matter or in `techwright.yml`. | Should | Met |
| FR-134 | A mistake in a poster's settings, theme or blocks shall stop the build with the file and the key. | Must | Met |
| FR-135 | A poster's settings (orientation, layout, theme, colours, logo, header, footer, variables and conditions) shall be set in `techwright.yml`, in the front matter, or on the command line. `techwright.yml` shall hold them for every poster or for one named poster. Each place wins over the one before. | Should | Met |
| FR-136 | A poster shall take the techwright Markdown of documents: includes, conditions, variables, captions and callouts. | Should | Met |
| FR-137 | A poster shall have full-width sections, timelines, trends in the stats, a references list, and charts drawn without the tool container. Its footer shall have three texts, logos and a QR code. | Could | Met |
| FR-138 | `techwright poster` shall print a poster to a one-page PDF of its paper size and orientation, with the Chromium of the tool container. | Should | Met |
| FR-139 | `techwright build` shall build the posters of `techwright.yml` after the documents, with their PDFs, and `-f poster` and a poster's name shall choose them. | Should | Met |
| FR-150 | A poster shall carry its theme's fonts on request: its own font files, and the web fonts of its stylesheet. Those shall be downloaded once and kept, all of them or only the subsets named. A failed download shall leave the link, with a warning. | Could | Met |
| FR-151 | A poster's PDF shall have its theme's web fonts inside, though the container that prints it has no network. Offline, it shall be printed with the fallback fonts and a warning. | Should | Met |
| FR-152 | A poster shall draw its diagrams as SVG where the tool can, and embed its pictures, SVG included. | Should | Met |
| FR-153 | A poster's columns shall be balanced by the measured height of their sections, in order: the shortest tallest column, then the most even. A section marked `{.flow}` may go on in the next column, between its blocks. `split` shall choose the columns by hand. | Should | Met |
| FR-154 | A poster's `[[CAPTION:]]` captions shall be numbered, Figure and Table, in order down the poster. | Should | Met |
| FR-155 | A poster's charts shall take the axis range, gridline step, value labels, axis title, markers, shading and dashed series asked for. A column or bar axis shall start at zero. | Could | Met |
| FR-156 | A poster shall have blocks for numbered steps, a gallery of pictures, progress towards targets, a checklist, a comparison, people and highlighted figures. | Could | Met |
| FR-157 | `version: git` on a poster shall take its version from Git, as on a document. | Could | Met |
| FR-158 | `techwright lint` and `techwright build --lint` shall lint the posters of `techwright.yml` with every rule but the document structure, acronym and passive voice rules. | Should | Met |
| FR-159 | `techwright poster --watch` shall build the posters again on every save of their sources and reload them in the browser, and show a failed build's error over the last good page. | Could | Met |
| FR-160 | A poster's sections shall say in braces what they are and how they are laid out: `{.stats}`, `{.abstract}`, `{.summary}`, `{.references}`, `{.wide}` and `{cols=}`. No heading name shall have a meaning of its own, and every part shall be placed in the order of the file. Each kind shall have a choice of looks (`style=`), and `colour=` shall colour every one. | Should | Met |
| FR-161 | `techwright docx --watch` and `techwright slides --watch` shall build again on every save. They shall serve an HTML preview of each file that reloads itself. The preview shall keep updating while Word or PowerPoint has the file open, and never overwrite a file of the user's. | Could | Met |
| FR-162 | The VS Code extension in `editors/vscode` shall start the live preview of the open file with the right command and show it beside the editor. It shall not draw techwright's blocks itself. | Could | Met |
| FR-163 | A poster shall show `$...$` and `$$...$$` maths as MathML, with no script. It shall have blocks for featured equations and terminal windows. The linter shall not read maths as prose. | Should | Met |
| FR-164 | A poster's native blocks shall be drawn with one shared set of drawing pieces. Each shall be registered with its syntax and an example. An all-SVG block shall be writable as an SVG file of its own. | Should | Met |
| FR-165 | A poster shall have blocks for values on a scale, such as bands with trigger points, dials and spectra. It shall have blocks for protocols and embedded systems, such as hex dumps, pinouts and instruments. It shall have blocks for shapes, such as pyramids, cutaways and memory maps. It shall have blocks for space and particle physics, such as orbits, Feynman diagrams and elements. | Could | Met |
| FR-166 | A `plot` fence shall expand a short preset into Vega-Lite or Vega, drawn by the tool container in the theme's colours. | Could | Met |
| FR-167 | Documents, decks and sites shall draw poster blocks and plots as pictures, in the theme of `diagrams.theme`. Their captions and sizes shall work as they do for diagrams. | Should | Met |
| FR-168 | The diagrams the tool container draws shall be in the poster's theme: Mermaid's colour scales, a Vega config and PlantUML skin parameters. A picture with no size shall get its viewBox size. Mermaid's architecture diagrams shall draw the icons of the image's packs with no network. | Should | Met |
| FR-169 | `techwright diagram` shall draw one diagram, poster block or plot as an SVG, PNG, WebP or PDF file, or every one of a Markdown file. It shall take a density and a card frame, draw again on every save, and list the types it draws. A Python function shall do the same. | Could | Met |
| FR-170 | Circuits, chessboards, music and scientific pictures shall be drawn by their libraries from a written form techwright reads, never from code in the fence. The scientific pictures are molecules, trees, ternary plots, sequence logos, set intersections, Smith charts, gene maps, chromaticity, sun paths and thermodynamic cycles. | Could | Met |
| FR-171 | Poster blocks shall take an icon (`icon=`) from the packs of the tool image or the project's own SVG files. A pack shall be downloaded once and checked against its checksum. The build report shall list each poster's icons with their licences, and a CC BY icon shall add its credit. | Could | Met |
| FR-172 | Poster blocks shall draw engineering notations with their own symbols. They are bow-ties, fault trees, GSN safety cases, Karnaugh maps, ladder logic, structograms, N-squared charts, IDEF0 and value stream maps. | Could | Met |
| FR-173 | `techwright slides -f html`, and an `html` output with `deck: true`, shall write an HTML deck of the same slides. It shall have keyboard navigation, an overview, a presenter view with the notes and a timer, and poster blocks inline. It shall print to a PDF of one slide a page, warn of a slide that overflows, and be a page of a site. | Could | Met |
| FR-174 | Inside Wave Terminal, the live preview of `--watch` and `techwright preview` shall open in a Wave pane, and `--wave` shall ask for it anywhere. `--no-wave` or `TECHWRIGHT_NO_WAVE` shall keep the browser. The next preview in the same Wave tab shall replace the pane. A `wsh` that is missing or fails shall never stop the preview, and techwright shall say why. Over Secure Shell (SSH) it shall print the address and the port forward instead. Outside Wave nothing shall change. | Could | Met |
| FR-175 | `techwright wave widget` shall print or add a Wave sidebar widget that picks a Markdown file and starts its preview. Adding it shall keep every other widget, never duplicate it, and leave a `widgets.json` that cannot be read alone. `update.ps1` shall add or update it when Wave is installed, before the Docker step, with `-NoWave` to skip it. | Could | Met |
| FR-176 | Inside Wave, `techwright doctor` shall report Wave's version and whether `wsh` answers, with a fix when it does not. A Wave problem shall be a warning, not a failure, and outside Wave there shall be no Wave line. | Could | Met |

## Tool container

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-140 | Every program that is not Python shall run in one container image built from a definition shipped in the package, tagged by the hash of that definition. | Must | Met |
| FR-141 | `techwright setup` shall install Docker Engine on Ubuntu or Debian, in WSL on Windows, after showing what it will run. | Should | Met |
| FR-142 | `techwright doctor` shall say what works, what does not and what to do about it. | Must | Met |
| FR-143 | `techwright tools` shall build, inspect, save, load and prune the image, and record tool checksums. | Should | Met |
| FR-144 | The scientific libraries shall be in a second, optional image built on the tool image and tagged by the hash of both definitions. It shall be built the first time a fence needs it, or by `techwright tools build --science`. | Could | Met |

## techwright web

| ID | Requirement | Priority | Status |
|---|---|---|---|
| FR-180 | With no accounts, `techwright web` shall be in single-user mode: the one user is named by `git config`, may do everything, and the server listens on this computer only. | Must | Met |
| FR-181 | `techwright web` shall have local accounts, with hashed passwords, and accounts that sign in with GitHub through the server's GitHub App. Once there is an account, every request shall need one. | Must | Met |
| FR-182 | Every project shall be a space, and its `techwright.yml` shall be able to name folders of it as spaces with roles. A user's role in a space shall be the highest of the file's, the server's grant and the server's default. | Must | Met |
| FR-183 | The roles shall be `reader`, `author`, `reviewer`, `approver` and `admin`. Seeing a file shall need `reader`, changing it or building `author`, and giving roles `admin`. A user shall not see what they have no role in. | Must | Met |
| FR-184 | A project folder named `@login` shall be that user's personal space, seen by no one else unless they give a role in it. | Should | Met |
| FR-185 | When someone signs in with GitHub, they and the admins shall be told of each space they may change whose GitHub repository they cannot push to through the App. | Should | Met |
| FR-186 | Users shall be notified in the page and on their own ntfy topic. They are told of a role given or taken away, a job of theirs that ended, and missing GitHub access. | Should | Met |
| FR-187 | The editor shall highlight, fold, hover and complete techwright's Markdown as the VS Code extension does, from one file built into the package, with nothing loaded from the internet. | Must | Met |
| FR-188 | On a phone, the page shall show one part at a time, with reading, finding and small edits. | Should | Met |
| FR-189 | The shared password of earlier versions shall become an admin account named `admin` when the server has no accounts yet. | Must | Met |
| FR-190 | Every project shall be a Git repository: a clone, or one the server makes for a folder that is not, starting with the project's files as they were. A project inside another repository shall have no history on the page. | Must | Met |
| FR-191 | The files edited in a project shall be committed about two minutes after the last edit, and when the editor leaves the page. Only those files shall be committed. The one who edited most is the author, and the others `Co-authored-by:`. | Must | Met |
| FR-192 | Save with message shall commit what changed so far as a named checkpoint, shown as one in the history. | Should | Met |
| FR-193 | A change shall be a branch `docs/<space>/<change>` in a Git worktree of its own, edited by everyone who opens it, leaving the main branch as it is. Several changes shall be open at once. | Must | Met |
| FR-194 | Commits shall be pushed, to GitHub with the author's token from their sign-in, renewed when it expires. The remote shall be fetched about every minute. A project with no edits waiting is fast-forwarded or merged. A clash is left undone, and the editors are told. | Must | Met |
| FR-195 | A file's history shall list its versions with their sections changed, show any version, and restore one as a new edit. History shall never be rewritten. | Must | Met |
| FR-196 | A file pasted or dropped into the editor shall be kept in `assets/` beside the page, with a link put in. Above 5 MB it shall go through Git LFS where Git LFS is installed. | Should | Met |
| FR-197 | A project shall be cloned from an `https://`, `ssh://` or `git@` address, optionally checking out only the folders its spaces name. | Should | Met |
| FR-198 | Each night, every project with no remote shall be bundled, and the server's accounts file copied, into a backup folder, keeping the last 14. `techwright web backup` shall make one at once. | Must | Met |
| FR-199 | A folder of a project with a `techwright.yml` of its own shall be a space, with the roles of that file's space whose path is `.`. | Should | Met |
| FR-200 | Everyone with a file open that they may change shall edit one shared document, seeing each other's typing at once, with each person's cursor and name. | Must | Met |
| FR-201 | The server shall write a live document to its file a moment after the last edit, naming everyone who typed in the commit. It shall also write it before a checkpoint, closing a change or leaving the page. | Must | Met |
| FR-202 | A change to a file from elsewhere (a pull, a restore, a change on the server) shall reach its live document as an edit. | Must | Met |
| FR-203 | A reader shall see a live document change, and their edits shall reach no one. | Must | Met |
| FR-204 | A file whose live document cannot be reached shall open as before, saved by the page. | Should | Met |
| FR-210 | `[[Page]]`, `[[Page|text]]`, `[[Page#Heading]]`, `[[path/page]]` and `[[space:Page]]` shall link to a page. It is found by its file name or title in the link's space, or by its path. `[[KEYWORD]]` and `[[KEYWORD: ...]]` with a directive's name in capitals shall stay directives. | Must | Met |
| FR-211 | A link shall lead to the page's heading in a document that has the page, and to its page on a site. It shall be its text in an output without the page. | Must | Met |
| FR-212 | Lint shall report a link to no page or heading (DOC006), a link more than one page could mean, and a misspelt directive (DOC014). | Should | Met |
| FR-213 | `techwright web` shall keep an index of pages, sections, links, tags and tasks. It shall be brought up to date on save and every half minute, and rebuilt by `techwright hub index`. | Must | Met |
| FR-214 | Search shall find sections of the pages a user can see, by every word typed, and name the section of each hit. | Must | Met |
| FR-215 | The page shall follow a link (Ctrl+click) and make a missing page from its link. It shall list the pages that link to a page, and find a page by name (Ctrl+K). | Must | Met |
| FR-216 | Renaming a page shall change the links to it that would no longer find it, keeping their heading and text. | Should | Met |
| FR-217 | Tasks (`- [ ]` lines, with `due:` dates) shall be listed across a project. Each user shall have a daily page and an inbox in their personal space. Notes shall be captured to the inbox from a page that a phone can add to its home screen. | Should | Met |
| FR-220 | A space shall name a blueprint in `techwright.yml` (`blueprint:`, or under a space of `spaces:`): a shipped one by name or a folder by path. A blueprint is a folder of plain files: `blueprint.yml` with its page types, templates, schema, rules and views, checked when the configuration loads. | Must | Met |
| FR-221 | Lint shall have the structure rule types `front-matter` (required fields, allowed values, patterns) and `required-headings` (headings, in order), and any structure rule shall be limited to pages of given `page_types`. A blueprint's rules shall check the pages of its space only. | Must | Met |
| FR-222 | The `coverage` generator shall show chapters as missing, empty, stub or written, or a grid of topics by page type with its gaps. A blueprint's coverage view shall add it to the build. | Should | Met |
| FR-223 | `techwright init --blueprint NAME` shall write a blueprint's skeleton and the folders of its page types, and name the blueprint in `techwright.yml`. | Must | Met |
| FR-224 | The web editor shall make a page of a type from its template, in the type's folder, and give a folder a shipped blueprint. It shall archive a page or folder, changing the links that would no longer find it. | Must | Met |
| FR-225 | techwright shall ship the Diátaxis and PARA blueprints. The Diátaxis blueprint shall carry its attribution and stay under CC BY-SA 4.0, with a `LICENSE` in each blueprint folder, and its guidance shall not be copied into new pages. | Must | Met |
| FR-226 | The web editor shall highlight the Structurizr DSL, fold its `{ … }` blocks, and offer snippets for the common elements, relationships and views. | Must | Met |
| FR-227 | The web page shall preview a `.dsl` workspace's views, one at a time with a picker, drawn again when a file of the workspace changes. A model that cannot be read shall keep the last good drawing and say why, at its line. | Must | Met |
| FR-228 | `c4 check` shall report each finding at the line that defines what it is about, in the file it is in. A workspace that cannot be read shall be `C4000` at the line of the error. Lint shall check `.dsl` files and the workspaces in the folders it lints. The web page's Lint and the space's docs-check shall include these findings. | Must | Met |
| FR-229 | The web page shall start Structurizr Local for a workspace through the server and show it under the page's own address, with no port of its own published. One Local shall run per workspace, stopped when idle. A layout saved there shall be committed as the change of the user who arranged it. | Must | Met |
| FR-230 | `c4 diff` shall report the elements, relationships, views and properties added, removed or changed between two models, or two Git versions of one. It shall match elements by their DSL identifiers and write text, Markdown or JSON. The web page shall show it for a version in a `.dsl`'s history. | Must | Met |
| FR-231 | `[[c4:Identifier]]` shall link to an element of the project's model: to its catalogue entry in built documents and sites, to its definition in the web page. The index shall record these links, the web page shall list the pages that mention each element, and lint shall warn (`C4005`) about an identifier no workspace defines. | Must | Met |
| FR-232 | A ```` ```query ```` fence shall list the pages or tasks of its space that match a query. It has `pages` or `tasks`, `from`, `where`, `order by`, `limit` and `show`. The fence shall become a table whose titles link to the pages, in the web preview and in every output. Lint shall report a query that cannot be read (`DOC004`). | Must | Met |
| FR-233 | Structure rules shall include `content` and `unique`. A `content` rule checks for numbered steps (required or forbidden), paragraphs over a number of words and a pattern the page must state. A `unique` rule reports a front matter value given to more than one page of a folder. | Must | Met |
| FR-234 | The Diátaxis blueprint shall warn about a how-to guide without numbered steps, and a tutorial that does not say what the reader will have. It shall also warn about long paragraphs in reference and numbered steps in explanation. | Should | Met |
| FR-235 | A blueprint shall be able to add generators (`views.generators`), with `{space}` for its space's folder. Their outputs shall be below the space. A generator of the project for the same output shall win. Lint shall not report an include of, or a link to, a file a generator writes before it is written. The spaces a project inside another names shall be spaces for links and queries. | Must | Met |
| FR-236 | An arc42 blueprint shall make the twelve chapters, a decision record type and a coverage page of the chapters. Chapters 3, 5 and 7 shall hold the C4 context, building block and deployment views (the `c4` generator). Chapters 9 and 12 shall hold the index of decision records and the glossary. Its files shall carry the CC BY-SA 4.0 licence and attribution of arc42. | Must | Met |
| FR-237 | A requirements blueprint shall have functional, quality and constraint page types with their ID patterns and status values. It shall report an ID given to two pages. Its traceability page shall list each requirement's status, arc42 chapter, C4 elements, references and tests. Counts by status and of those with no test shall lead it. | Must | Met |
| FR-238 | In a Johnny.Decimal space, a new page made in a category folder shall get the category's next ID. The ID shall be in its file name and front matter. Both `techwright new --page` and the web editor shall give it. The register shall keep the ID, apart from document numbers. | Must | Met |
| FR-239 | `control: none`, `light` or `controlled` in `techwright.yml` shall set a folder's document control, at the top level or for a space. The deepest folder that sets one shall win. A page shall leave control with `control: none` in its front matter, and pages that generators write shall not be checked. | Must | Met |
| FR-240 | Front matter shall have one name for the document number, `document_number`, and still read `document_id`, `document-number` and `id`. `status` shall be one of `Draft`, `In review`, `Approved`, `Superseded` and `Withdrawn`. `owner`, `approvers`, `classification`, `review_due`, `supersedes`, `superseded_by` and `applies_to` shall be the control fields. | Must | Met |
| FR-241 | Under `light` control, lint shall report a page without an owner or a valid status (`DOC015`) and a `review_due` date that has passed (`DOC016`), except for a closed document. `controlled` shall also need a document number, approvers, a review date and a `MAJOR.MINOR.PATCH` version. Lint shall report a number `doc-numbers.yml` does not list, and as an error a number on two pages (`DOC017`). | Must | Met |
| FR-242 | `techwright register` shall list a folder's numbered documents. It shall report numbers the register lacks, numbers on two pages or two files, and entries whose file is gone or has another number. It shall exit with status 1 when it finds any. `--add` shall write the missing numbers into the register. The `register` generator shall write the same list as a page. | Must | Met |
| FR-243 | Once a day and at start, `techwright web` shall tell the owner of each controlled document that is overdue or due for review within 14 days. It shall do so in the web page and by ntfy, once while unread. It shall tell the admins of a document number that pages of two projects use. | Should | Met |
| FR-244 | Request review on a change shall open its pull request where the project is on GitHub and the user signed in with GitHub. Elsewhere it shall start a review file, `.reviews/<branch>.yml`, committed in the change's branch. It shall set the page's status to `In review` and tell the space's reviewers. | Must | Met |
| FR-245 | Review comments shall be anchored to a page, a section path and the text they quote, with an author, a time, replies and a resolved flag. The web page shall show a page's comments in either kind of review the same way, each at the line where it is now. Comments, replies and resolving shall work on GitHub's review threads as on the review file. | Must | Met |
| FR-246 | Approving a page shall suggest the version from its section changes since the last release. A section removed, renamed or moved shall be a major change, one added or rewritten a minor change, and wording only a patch. The approver shall confirm or change the level. A higher version set in the front matter shall win, and the first release shall be `1.0.0` or the front matter's version. A page with no number, a closed page, or one unchanged since its last release shall be refused. | Must | Met |
| FR-247 | Approving shall merge the change. On GitHub it shall squash-merge the pull request and record the approval as a comment. Elsewhere it shall squash-merge on the server, refusing a clash. It shall then set the page's version and `status: Approved`, commit the page as the approver, and tag the commit `<document_number>/v<version>`. The tag shall record the approver, the page, the code version it applies to and the level. The author may approve. `techwright approve` shall do the same on the command line. | Must | Met |
| FR-248 | The `revision-history` generator shall list a document's approved versions from its tags: date, approver, code version and the sections changed since the version before. `techwright releases` shall list them too. | Must | Met |
| FR-249 | An approved version shall be frozen once, from its tag, into the formats of `release_formats`, Word and PDF by default. The pages it includes that generators write shall be generated from the tag first, as they shall be for a preview in `techwright web` when they are missing. `SHA256SUMS` and `release.json` shall go with the files. Freezing it again shall be refused, and `techwright release --verify` shall check the files. On GitHub the files shall go to a GitHub Release of the tag. Elsewhere they shall be committed in `releases/<number>/<version>/`. | Must | Met |
| FR-250 | The library page of `techwright web` (`/library`) shall list the approved versions of controlled documents and their frozen files. Each person shall see only the pages they may read, and no drafts. | Must | Met |
| FR-251 | In a source repository (spaces in folders, none the whole project), a document's `applies_to` shall default to the latest code tag, and document tags shall not count as code tags. Its GitHub Release shall not be marked as the repository's latest. Approve shall merge a pull request only when it touches nothing but the spaces' folders and document control's own files. It shall merge as the GitHub App, a ruleset bypass actor, where the server has the App's key. | Must | Met |
| FR-252 | techwright shall pull a missing tool or science image from a registry by the hash of its definition before it builds it. The registry shall default to `ghcr.io/markbac` and be set by `runtime.image` or `TECHWRIGHT_IMAGE_REGISTRY`, where `none` turns pulling off. Building shall stay the fallback. | Must | Met |
| FR-253 | techwright's CI shall publish both images to the GitHub Container Registry (GHCR), tagged by hash, when their definition changes on `main`. A release shall also tag them with its version and major version. `techwright tools pull` and `tools push` shall do the same by hand. | Must | Met |
| FR-254 | techwright shall provide the reusable workflows `docs-check`, `docs-site`, `docs-release` and `docs-review-due`, each with its actions pinned to commits. They shall take the techwright to install, the working folder and, for the check, a space. | Must | Met |
| FR-255 | `docs-check` shall run `check` and lint on the space's folders, send the lint issues to code scanning, and keep one comment on the pull request with the section changes. Outside GitHub it shall skip code scanning and the comment. | Must | Met |
| FR-256 | `docs-release` shall freeze the version of a document tag and make a GitHub Release with the files and their checksums. The Release shall not be the repository's latest in a source repository. Where the Release has its files already, it shall do nothing. | Must | Met |
| FR-257 | `docs-site` shall publish the site to GitHub Pages, or keep it as an artifact for another Pages site to put under a sub-path. `docs-release` may publish each approved version's site under `/<number>/v<version>/` of a branch. | Should | Met |
| FR-258 | `docs-review-due` shall keep one open issue listing the documents whose review is overdue or due soon, and close it when there are none. | Should | Met |
| FR-259 | `techwright init --workflows` shall write the callers, pinned to techwright's major tag, and a Dependabot file for GitHub Actions. In a source repository it shall write one check caller for each space, filtered to that space's folder. It shall keep any file that is there. | Must | Met |
| FR-260 | `techwright web` shall take GitHub's push webhook at `/hooks/github` and pull the pushed branch's worktrees at once. It shall refuse a delivery whose signature does not match `TECHWRIGHT_WEB_GITHUB_WEBHOOK_SECRET`. With a secret, it shall poll every ten minutes as a fallback. | Should | Met |
| FR-261 | A tag `vMAJOR.MINOR.PATCH` shall release techwright only when it matches `techwright.__version__`. The release shall move the major tag, such as `v0`, to it. | Must | Met |
| FR-262 | techwright's own user guide shall be a space with the Diátaxis blueprint and light control: each page a tutorial, how-to guide, reference page or explanation. Each page shall have a topic and sit in its kind's folder. Its coverage page shall show each topic's kinds of page. | Must | Met |
| FR-263 | techwright's own architecture shall be a space with the arc42 blueprint under controlled document control. It shall have the twelve chapters, one decision record for each decision, a glossary, and the generated C4 pages, from a model in `model/workspace.dsl`. Its index page shall be document PD-AD-001, built into one document from the chapters. | Must | Met |
| FR-264 | techwright's requirements shall be a space with the requirements blueprint and light control, with its traceability page generated. Every numbered document of the repository shall be in `doc-numbers.yml`. | Must | Met |
| FR-265 | In a space under document control, a blueprint's own list of `status` values shall not apply, so a page is checked against document control's statuses only. | Must | Met |
| FR-266 | A file brought in by `[[INCLUDE:]]` shall leave its own front matter out of the including document, keeping the line numbers of what follows. | Must | Met |
| FR-267 | A page of `techwright web`, such as `/library`, shall send a person who is signed out to the sign-in page. The API shall answer such a request with status 401. | Must | Met |
| FR-268 | Lint shall not report an include of a page a generator writes as missing. It shall not check such a page against the structure rules or as prose. The page name of a wiki link shall not be checked as prose, though its text shall. The examples shall have a space for each of the Diátaxis, requirements, arc42 and PARA blueprints. | Must | Met |
| FR-269 | `techwright web` shall show where you are as breadcrumbs, and find a page or a command from one box. The explorer shall show each page's status and each space's blueprint. A status bar shall show the branch, the save state and a way to sync. The page shall list a project's edited files and recent commits, and show a home page for each project. It shall open the user guide of its own version. | Should | Met |
| FR-270 | `techwright web` shall have a page at `/diagrams` for diagrams alone. It shall list the diagram files a person may read, and start one of any type from a template. Help on the type's language shall be beside the editor. The page shall highlight the text, redraw it as it changes, and show a mistake at its line. The drawing shall zoom, move and fill the window. It shall download as PNG, SVG and source. The types with a BPMN 2.0 file or an Excalidraw scene shall download as those too. A link shall open one diagram to view. A reader shall see only saved diagrams. | Should | Met |
