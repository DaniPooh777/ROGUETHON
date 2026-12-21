# architecture-docs

Documentación de arquitectura en `docs/` (español, Mermaid, front matter con `sources`/`verified`) generada con `/skill:architecture-docs init`. Sin commits ni push hasta aprobación del usuario.

## Specs

S1. El usuario invocó el skill architecture-docs con `init`: "Run the command the user asked for".
S2. "Arranca con todo pero no quiero push ni comits aún de esto hasta que lo apruebe" — no se hace commit ni push de nada de esto.
S3. Guardado: "v1 actual, v2 como pendiente" (elección del usuario al arrancar, cuando v1 era lo vigente). Evidencia posterior (L3): el commit 3786d37 implementa v2 (JSON + LZMA, sin pickle) y rechaza v1/legacy con `SaveError`; por lo tanto los docs describen v2 como formato vigente y mencionan v1 solo como formato viejo rechazado. `verified` pasa a 3786d37.
S4. "Ground every statement. Name the file, symbol or command it comes from (`src/payments/service.ts:PaymentService.capture`). Read the code before writing about it; never describe code you have not opened."
S5. "Never invent numbers or policy. ... write the question under **Open questions** in that document and leave the value as `TBD (owner: …)`."
S6. "Mark inference. Anything deduced rather than read (intent, why a module exists) goes in as `> Inferred: …` so a human confirms or corrects it."
S7. "Match the project. Write in the language the existing docs (or README) use" — español (README.md y docs/arquitectura.md están en español); identificadores y código en inglés.
S8. "Diagrams are Mermaid inside fenced ```mermaid blocks, using `flowchart`, `sequenceDiagram`, `stateDiagram-v2`, `erDiagram` and `classDiagram` only ... Keep one idea per diagram, under ~25 nodes. No emoji in diagrams."
S9. Front matter en cada documento: `title`, `owner`, `sources`, `verified: 73f8dd2`, `status: current`. `docs/README.md` no lleva front matter (el check lo exceptúa).
S10. "Small projects: Skip what has no content rather than leaving empty files" — en features, omitir `data.md`/`states.md`/`flows.md` si no hay material y decirlo en el README de la feature.
S11. `docs/arquitectura.md` se conserva (tests/test_docs_anchors.py verifica sus anclas); solo se le agrega front matter.
S12. `docs/README.md` se escribe último y enlaza todos los documentos; `docs/glossary.md` define los términos de dominio (el glosario no tiene código fuente: `sources: TBD`, `status: current`).
S13. Al cierre se corre `node <skill>/scripts/docs-check.mjs` desde la raíz y se corrigen sus hallazgos.
S14. "Quiero que tengas en cuenta la estructura que sigo en el ReadMe que ya está publicado" — opción elegida: "Estilo del README en todos los docs". Todos los documentos adoptan el estilo del README publicado: H1 y H2 con prefijo emoji (🎯, ⌨️, 👾, 🧪, 🍖, 🗺️, 🗂️, 🚀…), H3 sin emoji, títulos y secciones en español con los nombres del README (Generación procedural, Combate por turnos, Enemigos, Inventario y equipo, Objetos consumibles, Sistema de hambre, Interfaz y controles, Guardado y carga; Preguntas abiertas, Hallazgos, Véase también, Modelo de datos, Flujos, Estados), tablas con categorías en negrita; sin emoji dentro de diagramas Mermaid ni en bloques de código, y sin tocar anclas.

## Tasks

- T1 — S1, S4-S9, S11 — worker: docs de arquitectura C4 (`docs/architecture/c4-context.md`, `c4-containers.md`, `deployment.md`, `nfr.md`) + front matter en `docs/arquitectura.md` — commit: ———
- T2 — S1, S4-S9 — worker: docs de operación y seguridad (`docs/operations/local-setup.md`, `deploy-and-rollback.md`, `config.md`, `errors.md`; `docs/security/threat-model.md`, `data-classification.md`) — commit: ———
- T3 — S1, S3-S10 — worker: feature `procgen` (`docs/features/procgen/`) — commit: ———
- T4 — S1, S4-S10 — worker: feature `combat` (`docs/features/combat/`) — commit: ———
- T5 — S1, S4-S10 — worker: feature `enemy-ai` (`docs/features/enemy-ai/`) — commit: ———
- T6 — S1, S4-S10 — worker: feature `inventory` (`docs/features/inventory/`) — commit: ———
- T7 — S1, S4-S10 — worker: feature `consumables` (`docs/features/consumables/`) — commit: ———
- T8 — S1, S4-S10 — worker: feature `hunger` (`docs/features/hunger/`) — commit: ———
- T9 — S1, S4-S10 — worker: feature `ui` (`docs/features/ui/`) — commit: ———
- T10 — S1, S3-S10 — worker: feature `savegame` (`docs/features/savegame/`) — commit: ———
- T11 — S12 — parent: `docs/glossary.md` — commit: ———
- T12 — S12 — parent: `docs/README.md` — commit: ———
- T13 — S13 — parent: correr `docs-check.mjs` y corregir — commit: ———
- T14 — S14 — parent: aplicar el estilo del README (emoji en H1/H2, nombres en español) a los 44 docs — commit: ———
- T15 — S4, S9 — parent: reconciliar docs con a515270 y 9ee2409 (anclas de message_log, dispatch_event en combate, verified 9ee2409) — commit: ———

## Log

L1: (skill architecture-docs adjunto) `init`
L2: "Arranca con todo pero no quiero push ni comits aún de esto hasta que lo apruebe"; guardado: "v1 actual, v2 como pendiente"
L3: Evidencia: HEAD avanzó a 3786d37 «feat(save): replace pickle savegame with JSON object-table format v2» (core/savegame.py, tests/test_savegame.py, docs/arquitectura.md, odd/tasks/savegame-v2.md). v2 es ahora el código vigente y `odd/tasks/savegame-v2.md` queda implementado; se reescribe S3 para documentar v2 como actual.
L4: "Quiero que tengas en cuenta la estructura que sigo en el ReadMe que ya está publicado" → opción elegida: "Estilo del README en todos los docs".
L5: Evidencia: HEAD avanzó a 9ee2409 con a515270 (refactor(ui): replace deprecated tcod EventDispatch and image.load — core/setup_game.py, ui/input_handlers.py, docs/arquitectura.md) y 9ee2409 (perf(ui): cache wrapped message log lines across frames — ui/message_log.py, tests, docs/arquitectura.md). Se remapearon las anclas de ui/message_log.py, se actualizó la dependencia de despacho en combat/README.md y se subió verified a 9ee2409 en los 44 docs.
