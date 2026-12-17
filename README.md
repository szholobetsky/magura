![magura](https://raw.githubusercontent.com/szholobetsky/simrgl/main/images/logo/magura.png)

# magura

The image of a term across a code base, without a build. Magura reads what the
pantheon already indexed — a 1bcoder glossary and a svitovyd map — and builds nothing.

## What it does

```
magura image min-alias-length --map .svitovyd/<name>/map.txt
min_alias_length   (covers 1.00)
    defined in src/sqlfluff/core/default_config.cfg
    used in    src/sqlfluff/rules/aliasing/AL06.py
    used in    src/sqlfluff/rules/aliasing/__init__.py
    used in    test/fixtures/rules/std_rule_cases/AL06.yml

magura search "add a new lint rule that reports identifiers longer than 8 characters" \
    --glossary .1bcoder/glossary/sqlfluff-docs --map .svitovyd/<name>/map.txt
```

- **image** — the code names that carry a term (every word of the term is a subword of
  the name; plurals folded), the files that define them and the files that use them
  (svitovyd's `links → target (kind:name)`).
- **search** — task text → the glossary terms it holds → their images → files, each with
  the term and the name it came through. Meant as a fourth source beside simargl,
  gamayun and svitovyd: the task speaks the language of the problem, the code its own,
  and the glossary stands between them.

```
magura consensus "add a new lint rule that reports identifiers longer than 8 characters"
magura consensus "<task>" --tools gamayun,svitovyd,glossary --format paths
```

- **consensus** — any of six sources on one task, their ranked lists fused by reciprocal rank fusion
  (equal weights, k = 60): simargl (vectors of past tasks), gamayun (statistics of the
  history), svitovyd (the code map), bm25 (the words of the whole code, comments too: `svitovyd bm25 index`
  writes the index; simrgl exp21.11: 697 -> 740 gold files on 264 tasks of three projects), the glossary (the images above), boyan (the project's own
  vocabulary, `<folder>/.boyan/`). boyan answers first: its names' files are a list of their own, and its
  project words (D-masks) are appended to the query the others get (`words=False` / `"words": false`
  keeps the query as typed); simrgl exp17.8: a newcomer's paraphrases 119 -> 144 gold files in the
  fused top 10, the developers' text 141 -> 145. Every source is
  optional: without simargl nothing needs Ollama. Besides the fused top, each source's own
  best files outside it ("singles") — a file only one source finds sinks in the fusion.
  `--format paths` gives the fused top + the singles: the set to look at.

```
magura trace severity --scope issue     # mentions by layer and kind, arrows between files, history bridges
magura dead weight                      # used, or only defined and carried (a candidate for a person)
magura ui --root C:\path\to\project     # the web UI, http://127.0.0.1:8092
```

- **trace** — a field's mentions line by line: the layer of the file (by path; a project corrects
  the rules in `.magura/layers.txt`) and the kind of the line (definition, copy, transform,
  consume, output, unknown). Arrows between files: Java imports (a getter read, a setter write),
  the database (a column of a DDL or a migration and a MyBatis query that names its table),
  a mapper and the classes it maps, the calls of a svitovyd map of depth 3 (`.svitovyd/map_d3.txt`,
  kept when the caller imports the target); and gamayun's history bridges (files changed together).
- **ui** — Flask + waitress, as the rest of the pantheon (8 themes, 6 languages): Consensus (the
  sources ticked, the fused top, the singles), Trace (the picture: lanes of layers, file cards with
  the kinds of their mentions, arrows; click a file for its arrows and mentions, a line for the
  code around it), Image, Search, Remote. Listens on 127.0.0.1; `--bind 0.0.0.0` (or `"bind"` in `~/.magura/config.json`)
  opens it to the network; a foreign `Host` (DNS rebinding) or another site's request is refused, and with no password every page warns where it is visible — set one with the lock button
  (HTTP Basic auth, `~/.magura/config.json`) or mark the address as a private network.
- **Remote** — a remote project: Consensus over simargl, gamayun, svitovyd, boyan (port 8094) and an
  alkonost glossary running on other devices (phones), nothing downloaded but the glossary and its map (the
  term -> code matching runs here). Per source: address, port, login, password and the project's
  name there — written into `~/.magura/remote.json` (plain text, like every tool's password) and
  never shown on the page again; saving a source again replaces it. The project then appears in
  the project list (🌐). Companions and moved/gone paths need the indexes here and are left out.

No LLM. The design is in `concepts/MAGURA.md` of the
[simrgl](https://github.com/szholobetsky/simrgl) research repository.

## Install

```
pip install -e .
python -m pytest tests
```

---

## Open it to the network

By default `magura ui` listens on `127.0.0.1`: only this computer can open http://127.0.0.1:8092/.
To let other devices open it (a phone, a teammate's laptop):

```bash
magura ui --bind 0.0.0.0
```

or once for every start, by hand in `~/.magura/config.json`:

```json
{"bind": "0.0.0.0"}
```

`--bind` wins over the file. No page can write `bind` — only a person editing the file. Then open
`http://<this machine's IP>:8092/` on the other device. With no password every page warns where
it is visible: set one with the lock button in the corner (HTTP Basic auth, kept in the same file
as `auth_user` / `auth_pass`), or mark the network as private there.

Whatever the address, requests are checked:

- a `Host` that is not this machine gets 421 (the guard against DNS rebinding). An IP, `localhost`,
  a name without a dot (`minipc`), `.local` / `.lan` and this computer's own name pass; a name of
  yours with dots (a domain behind a proxy) goes into `"allowed_hosts": ["tools.example.org"]` in
  the same file;
- a browser request from another site gets 403; curl and the other tools pass.

Remote in another magura reaches this one's tools only when they are open this way.

`--host` is never where a pantheon tool listens: where a tool has `--host`, it is the Ollama address.

## Part of the SIMARGL toolkit

magura is one of fifteen tools that together form an **intellectual development support system**:

| Tool | Role |
|---|---|
| **[simargl](https://github.com/szholobetsky/simargl)** | Task-to-code retrieval — given a task description, finds which files and modules are likely affected, using semantic similarity over git history |
| **[svitovyd](https://github.com/szholobetsky/svitovyd)** | Project map — scans any codebase and produces a structural map of definitions and cross-file dependencies; queried from the CLI, a web UI with a layered map, or an MCP server |
| **[1bcoder](https://github.com/szholobetsky/1bcoder)** | AI coding assistant for small local models — surgical context management, agents, parallel inference, proc scripts |
| **[yasna](https://github.com/szholobetsky/yasna)** | Session memory — indexes conversations from all AI agents so you can find what was discussed, when, and where |
| **[radogast](https://github.com/szholobetsky/radogast)** | Context drift monitor — measures how far an AI agent's conversation has drifted from the original task |
| **[vyrii](https://github.com/szholobetsky/vyrii)** | Local AI web UI — chat, translate, web research, RAG and file management in the browser (Flask); powered by Ollama or any OpenAI-compatible backend |
| **[syryn](https://github.com/szholobetsky/syryn)** | Bluetooth identity beacon for headless devices — the device's IP is its Bluetooth name; hostname, mDNS and network interfaces on request |
| **[alkonost](https://github.com/szholobetsky/alkonost)** | Browser cockpit for 1bcoder's flows — the `deepagent_*` spec pipeline (plan tree → specs → task board) and the glossary (build, browse, search), tuned for small local models |
| **[gamayun](https://github.com/szholobetsky/gamayun)** | Statistical ontology without an LLM — builds triples of terms, identifiers, files and modules from task history or a folder of documents and code; every triple carries its significance test |
| **[mokosh](https://github.com/szholobetsky/mokosh)** | Dataset gathering — commits of a git repository and the tasks of its tracker (Jira, GitHub, GitLab, YouTrack) in one SQLite database that the other tools read |
| **[magura](https://github.com/szholobetsky/magura)** | The image of a term across the code, without a build — glossary term → code names → files; the consensus of simargl, gamayun, svitovyd, the glossary and boyan with each source's singles; a field traced through the layers |
| **[boyan](https://github.com/szholobetsky/boyan)** | The project's own vocabulary — the names a project uses for its parts, learned from its files and task history without an LLM, and a translator (word2vec on the project) from anyone's words to those names and their files; magura's fifth, independent source |
| **[khors](https://github.com/szholobetsky/khors)** | Markdown document editor inside vyrii and alkonost — write beside the chat, a small local model rewrites the selection or writes at the cursor (shown as a diff to accept), Save as md / ODT / ODP in a theme with formulas and diagrams as LibreOffice objects |
| **[chur](https://github.com/szholobetsky/chur)** | Projects as folders of md files — a table of your projects with their fields (sort, filter, saved views), a full-text search that shows the place, the values used in each field, and the same words in the other tools' records (yasna, 1bcoder, alkonost, vyrii); no database, the files are the only truth |
| **[panteon](https://github.com/szholobetsky/panteon)** | The pantheon in one install — `pip install panteon` (Linux: `pipx install --include-deps panteon`) brings every tool; `panteon status` / `update` find every copy on the computer and update each the way it was installed; `panteon doctor` checks Python, PATH, Ollama's models by class and the autostart of vyrii and syryn |

- **simargl** finds the code related to a task by vector search over the task history (embeddings).
- **svitovyd** answers: *how is the code structured and what depends on what?*
- **1bcoder** answers: *how do I work with local models efficiently?*
- **yasna** answers: *where did I already discuss this?*
- **radogast** answers: *is the AI agent still on track toward the goal?*
- **vyrii** answers: *how do I access all of this through a browser?*
- **syryn** answers: *what is the address of this headless device?*
- **alkonost** answers: *how do I turn one task description into a reviewed, working plan — and see the project's glossary — without a big model or a big context window?*
- **gamayun** finds the code related to a task through an ontology of significant links between words, files and modules (no LLM).
- **mokosh** prepares the initial dataset from version control and the issue tracker.
- **magura** answers: *where does this business term live in the code, and which files do all the tools point to?*
- **boyan** answers: *what does this project call the thing I am describing, and where does it live?*
- **khors** answers: *how do I turn a chat, a plan or my notes into a document I can hand over — a text or slides — with a small model's help?*
- **chur** answers: *what am I working on, what did I decide in each project, and where did I write it down?*
- **panteon** answers: *how do I install, update and check all of this in one go?*

Together they cover the full development loop: gather the history, understand the codebase, find relevant history, work with AI locally, remember what was decided, and verify the context stays on target.

The name comes from Slavic mythology. Magura (Магура) is a winged warrior maiden, daughter of Perun, who flies over the battlefield, inspires the warriors and finds the fallen to give them the water of life. A fitting name for a tool that follows one term through every layer of the code and finds each place it lives.

---

## License

MIT. See [LICENSE](LICENSE).

## About

(c) 2026 Stanislav Zholobetskyi, Oleh Andriichuk  
Institute for Information Recording, National Academy of Sciences of Ukraine, Kyiv  
PhD research: «Intelligent Technology for Software Development and Maintenance Support»
