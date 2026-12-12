# EditalFinder — Mapa Técnico e Documentação do Projeto

Documentação técnica de referência e auditoria (somente leitura do código-fonte). **Não substitui** correções de bugs nem alterações de schema.

| Data | Escopo |
|------|--------|
| 2026-06-03 | Mapa geral inicial alinhado ao schema auditado em staging |
| 2026-12-12 | Revisão completa: Backend V1 atualizado, inclusão do Backend V2 (M0–M3.2), Frontend 1.1–1.2B / Security 1.0–1.2, Desktop Tauri, suíte de QA/Playwright/CI e revisão do inventário de bugs e dívidas técnicas |

**Fonte de verdade do banco (V1 / staging):**

- [`backend/database/schema_current.sql`](../backend/database/schema_current.sql) *(gerado por introspecção OpenAPI em 2026-06-03; atenção à migration posterior `20260610_security_1_0b_edital_admin_write_policy.sql`)*
- [`backend/docs/backend/DATABASE_CURRENT_SCHEMA.md`](../backend/docs/backend/DATABASE_CURRENT_SCHEMA.md)

**Referências da fundação paralela (Backend V2):**

- [`backend/V2/docs/v2/MIGRATION_PLAN.md`](../backend/V2/docs/v2/MIGRATION_PLAN.md)
- [`backend/V2/EDITALFINDER_V2_M32_RESULTADOS.md`](../backend/V2/EDITALFINDER_V2_M32_RESULTADOS.md)
- [`backend/V2/supabase/migrations/`](../backend/V2/supabase/migrations/) *(migrations candidatas V2, ainda sem deploy integrado ao runtime)*

Documentação legada parecida (manter apenas como histórico; diverge do estado atual): `backend/docs/sql/schema_consolidado_editalfinder.sql`, `backend/CORE/schema_sql_completo.sql`, `frontend/EditalFinder-React/schema_sql_completo.sql`, `backend/docs/FRONTEND_BACKEND_CONTEXT.md`.

---

# 1. Visão geral do projeto

## O que é

O **EditalFinder** é uma plataforma de inteligência de oportunidades voltada para consultoria, pesquisa, inovação e captação de recursos. Agrega, classifica e disponibiliza em interface web e desktop:

- editais e chamadas públicas (nacionais e internacionais);
- linhas de crédito e programas de fomento;
- notícias científicas, tecnológicas e institucionais;
- pesquisas, relatórios técnicos e publicações;
- portais estratégicos (fornecedores, procurement e investimentos);
- concursos públicos, vestibulares, seleções militares/aeroespaciais e residências;
- workspace de consultoria (clientes, radar de compatibilidade, acompanhamento, favoritos, pré-cadastro de projetos e exportação PDF/XLSX).

## Problemas que resolve

- **Descoberta:** centralizar oportunidades dispersas em mais de 100 fontes (órgãos federais/estaduais BR, bancos de fomento, defesa, EUA, UE, UK, China e Japão) e 20 crawlers de concursos/vestibulares.
- **Triagem e qualificação:** filtros por prazo, status de validade, área temática, escopo geográfico, tipo de recurso e remoção defensiva de ruído/duplicatas.
- **Consultoria:** gestão de clientes por consultor/admin, cálculo de compatibilidade no Radar de Fomento, favoritos com alertas de prazo, plano de ação e geração de PDF de pré-cadastro de projeto.
- **Operação e evolução:** pipeline Python V1 alimentando o Supabase em staging/produção, enquanto uma **arquitetura Backend V2** está sendo construída em paralelo de forma estritamente offline e auditável (`Projeto/backend/V2/`).

## Módulos principais (produto)

| Módulo | Rota / Onde vive | Persistência / Fonte de dados |
|--------|------------------|-------------------------------|
| Dashboard | `/dashboard` | Views `vw_*_front`, agregações client-side |
| Editais / oportunidades | `/editais`, `/edital/:id` | `public.edital`, view `vw_editais_front`, `edital_anexo` |
| Radar de Fomento | `/radar-fomento` | `vw_editais_front` + `cliente` + Web Worker (`radarMatchWorker.js`) |
| Workspace do Consultor | `/workspace-consultor` | `cliente` + views + `edital_favorito` + estado operacional em `localStorage` |
| Notícias | `/noticias` | `public.noticia`, `vw_noticias_front` |
| Pesquisas | `/pesquisas` | `public.pesquisa`, `vw_pesquisas_front` |
| Portais Estratégicos | `/portais-estrategicos` | `public.portal_estrategico`, `vw_fornecedores_front`, `vw_investimentos_front` |
| Concursos e Seleções | `/concursos` | `public.concurso_selecao`, `vw_concursos_front`, `vw_vestibulares_front` |
| Cadastros / Admin | `/cadastros` | `edital` (escrita admin), `usuario`, `cliente`, `organizacao` (opcional), pré-cadastro (`localStorage`) |
| Índice de Compatibilidade | `/indice` *(oculto no menu por padrão)* | Catálogo de editais (feature flag `VITE_ENABLE_INDICE`) |
| Favoritos e Alertas | integrado em Editais/Consultor | `edital_favorito`, `vw_editais_favoritos_front` |
| Feedback de edital | modal por edital | `edital_feedback` (ou endpoint configurável) |
| Reportar problema (app) | botão/modal global | Gmail Web Compose (`Suporte.EditalFinder@gmail.com`) → `mailto:` → fila `localStorage` |
| Ajuda / Tutorial | modal contextual global | `src/components/help/helpContent.js` (sem banco) |
| Workspace Científico | `/workspace-cientifico` *(desativado)* | Redireciona para `/dashboard`; código legado arquivado/inativo |

**Regra de produto:** nem toda oportunidade estratégica é um edital — portais de fornecedores, procurement e hubs de investimento ficam isolados em `portal_estrategico`, concursos/vestibulares em `concurso_selecao`, e notícias/pesquisas em `noticia`/`pesquisa`, evitando poluir o Radar de Fomento.

## Fluxo geral dos dados (V1 em operação)

```text
Fontes externas (sites, APIs, PDFs, bancas de concursos)
        │
        ▼
Crawlers / scrapers (backend/<fonte>/, backend/concursos/, backend/scripts/crawl_*.py)
        │
        ▼
JSON padronizado (backend/CORE/transformer/*_standardized.json + outputs/)
        │
        ▼
CORE/transformer.py  →  normalização, PDF, datas, taxonomia, content_routing
        │
        ▼
CORE/loader.py / scripts/load_*.py  →  dry-run → apply staging (upsert Supabase)
        │
        ▼
PostgreSQL (Supabase) — 13 tabelas + 11 views (vw_*_front / vw_*_admin) + RLS
        │
        ▼
Frontend React (Web) / Desktop Tauri (EXE Windows) — @supabase/supabase-js (anon + RLS)
        │
        ▼
Usuário (ADMIN, CONSULTOR ou FUNCIONARIO)
```

> **Paralelo em construção (Backend V2):** `Projeto/backend/V2/` implementa uma fundação offline pura (Pydantic V2, contratos de validação, identidade, normalização semântica, extrator determinístico M3.1 e avaliador semântico M3.2 sobre corpus congelado) que **ainda não se conecta** ao Supabase, aos crawlers V1 ou ao frontend.

## Fluxo geral do usuário

```text
Login (/login — Supabase Auth) → /auth/callback
        │
        ▼
Dashboard (/dashboard) — visão geral, métricas, prazos críticos, atalhos
        │
        ├── Editais (/editais) — filtros, badges de validade, favoritos, export XLSX/PDF
        ├── Detalhe (/edital/:id) — metadados, anexos, links externos oficiais, reportar erro
        ├── Radar de Fomento (/radar-fomento) — cliente × oportunidades (Web Worker + lista virtualizada)
        ├── Workspace do Consultor (/workspace-consultor) — triagem, pipeline, plano de ação, briefing
        ├── Conteúdo: Notícias (/noticias) | Pesquisas (/pesquisas) | Portais (/portais-estrategicos) | Concursos (/concursos)
        └── Cadastros (/cadastros) — editais manuais, clientes, usuários (admin), pré-cadastro de projeto (PDF)
```

Navegação centralizada no menu hambúrguer (`src/components/layout/AppNavigationMenu.jsx` + `appNavigationConfig.js`).

## Camadas: Banco vs Backend V1 vs Backend V2 vs Frontend vs Desktop EXE

| Camada | Papel | Tecnologia |
|--------|-------|------------|
| **Banco (V1)** | Persistência, RLS, Auth, views para UI | Supabase (PostgreSQL 15+ + PostgREST + Auth) |
| **Edge Functions** | Suporte pontual serverless (feedback) | Deno / TypeScript (`send-app-feedback-email` via Resend; `report-edital-feedback` esqueleto) |
| **Backend V1** | Crawlers, ETL, classificação, auditorias, cargas | Python 3.12+ (CLI/scripts; **sem** servidor HTTP próprio consumido pelo app) |
| **Backend V2** | Nova fundação de domínio, extração e avaliação offline | Python 3.11+ + Pydantic V2 + `pytest`/`ruff`/`mypy --strict` (isolado do Legacy) |
| **Frontend Web** | SPA de consulta, radar e consultoria | React 19 + Vite 8 + React Router 7 + Supabase JS direto |
| **Desktop EXE** | Mesmo frontend empacotado em WebView2 Windows | Tauri 2 (Rust + `tauri-plugin-opener`, instalador NSIS) |

**Importante:** não existe backend FastAPI/Flask/Node servindo API REST para o React. O frontend fala diretamente com o Supabase via `@supabase/supabase-js` usando exclusivamente a chave `anon` com RLS.

---

# 2. Tecnologias utilizadas

| Camada | Tecnologia / biblioteca | Onde aparece | Função |
|--------|-------------------------|--------------|--------|
| Backend V1 — linguagem | Python 3.12+ (venv local em `Projeto/.venv`) | `backend/`, `CORE/`, `scripts/` | Crawlers, ETL, auditorias, testes |
| Backend V1 — DB client | `supabase` (`supabase-py`) | `CORE/db.py`, `CORE/loader.py`, `scripts/load_*.py` | Upsert/select staging |
| Backend V1 — env / HTTP / HTML / PDF | `python-dotenv`, `requests`, `beautifulsoup4`, `pypdf` | `CORE/`, crawlers | Carregamento `.env`, coleta, parsing HTML/PDF |
| Backend V1 — testes | `pytest` | `backend/tests/` (**47** `test_*.py`) | Regressão CORE, crawlers, concursos, RLS |
| Backend V1 — manifesto de deps | `Projeto/backend/requirements.txt` | `backend/requirements.txt` | Dependências mínimas da V1 (compatível com Linux x86_64/ARM64 e Windows) |
| Backend V2 — linguagem e manifesto | Python `>=3.11`, `pyproject.toml` + `uv.lock` | `backend/V2/` | Ambiente reproduzível isolado da V1 |
| Backend V2 — runtime | `pydantic>=2,<3` + stdlib | `backend/V2/src/editalfinder_v2/` | Contratos imutáveis, validação, extração e avaliação |
| Backend V2 — qualidade | `pytest`, `ruff`, `mypy --strict` (`pydantic.mypy`) | `backend/V2/tests/` (**52** `test_*.py`, 2.165 testes) | Testes, lint, tipagem estrita |
| Banco de dados | PostgreSQL 15+ (Supabase), `pgcrypto`, RLS | `backend/database/`, `backend/migrations/` | Tabelas, views `vw_*_front`, policies |
| Edge Functions | Deno / TypeScript + API **Resend** | `backend/supabase/functions/` | Envio de e-mail de feedback do app |
| Frontend — core | React 19 (`19.2.4`), React Router 7 (`7.17.0`), Vite 8 (`8.0.16`) | `frontend/EditalFinder-React/` | SPA e build web/tauri |
| Frontend — dados / perf | `@supabase/supabase-js` (`2.99.2`), `react-window` (`1.8.11`), Web Worker | `src/services/`, `src/workers/` | Auth, queries, virtualização e match Radar |
| Frontend — exportações | `exceljs` (`4.4.0`, substituiu `xlsx`), `jspdf` (`4.2.1`), `jspdf-autotable` (`5.0.7`) | `src/utils/export/`, `src/services/pdfExportService.js`, `precadastroProjetoPdf.js` | Export XLSX sanitizado e relatórios PDF |
| Frontend — testes e QA | Node `node:test` (29 arquivos), `@playwright/test` (`1.60.0`, 13 specs), `pywinauto` (Windows smoke) | `tests/e2e/`, `qa/`, `.github/workflows/qa.yml` | Unitários, E2E web, relatórios QA e CI |
| Frontend — lint | ESLint 9 (`9.39.4`) | `package.json` | **Inoperante** no momento (falta `eslint.config.js`) |
| Desktop | Tauri 2 (`2.11.2`, Rust 2021), `@tauri-apps/api`, `@tauri-apps/plugin-opener` | `src-tauri/` | App desktop Windows (`.exe` NSIS) |
| Deploy web | `gh-pages`, `cpy-cli` (`404.html` SPA fallback) | `package.json` | GitHub Pages em `/editalfinder/` |

**Estado global no frontend:** Context API (`AuthContext`, `SettingsContext`, `AppFeedbackContext`, `AppHelpContext`).  
**Formulários e gráficos:** formulários controlados com `useState` (sem React Hook Form); gráficos do Dashboard construídos em CSS/JSX próprio (sem Chart.js/Recharts).

---

# 3. Estrutura de pastas

```txt
editalfinder/                                      # Raiz do repositório Git
├── Readme.md                                      # Apresentação geral (contém trechos defasados; ver seção 13)
├── .gitignore
└── Projeto/                                       # Raiz efetiva do projeto
    ├── .github/workflows/qa.yml                   # CI GitHub Actions (unit + build + Playwright E2E)
    ├── .venv/                                     # Venv Python local (não versionado)
    ├── como rodar testes via e2e(QA).txt          # Cola rápida para rodar Playwright E2E
    ├── docs/                                      # Documentação transversal
    │   ├── PROJECT_TECHNICAL_MAP.md               # ★ Este documento
    │   ├── DESKTOP_APP_WINDOWS.md
    │   ├── DESKTOP_AUTO_UPDATE_PLAN.md
    │   ├── DESKTOP_RELEASE_CHECKLIST.md
    │   └── DESKTOP_RELEASE_PROCESS.md
    ├── scripts/
    │   └── create_desktop_release.py              # Empacota instalador NSIS + SHA256SUMS + README_RELEASE
    ├── releases/                                  # Artefatos desktop locais (exe gitignored)
    │
    ├── backend/                                   # Python ETL V1 + Fundação V2 + Supabase
    │   ├── CORE/                                  # Núcleo V1 (63 .py): db, loader, transformer, classificadores
    │   │   ├── transformer/                       # JSONs *_standardized.json por fonte
    │   │   └── logs/
    │   ├── config/                                # 6 JSONs (source_readiness, pipeline_sources, news_research_sources, ...)
    │   ├── scripts/                               # 112 scripts .py (load, audit, validate, recrawl, dry-run, shadow)
    │   ├── concursos/                             # 20 crawlers de concursos/vestibulares/militares/residências + common.py
    │   ├── database/
    │   │   └── schema_current.sql                 # ★ Schema auditado V1 (staging)
    │   ├── migrations/                            # 9 migrations SQL versionadas + DANGER_RESET_STAGING_SCHEMA.sql
    │   ├── supabase/functions/                    # Edge Functions (send-app-feedback-email, report-edital-feedback)
    │   ├── docs/                                  # Docs operacionais, SQL propostas e DATABASE_CURRENT_SCHEMA.md
    │   ├── tests/                                 # 47 arquivos test_*.py (pytest V1)
    │   ├── audit_reports*/                        # 27 diretórios de relatórios de auditoria
    │   ├── main.py                                # Orquestrador CLI V1
    │   ├── requirements.txt                       # Dependências Python da V1 (Linux/Windows)
    │   ├── main_legacy_pipeline.py                # Pipeline monolítico legado (lista SCRAPERS)
    │   ├── <fonte>/                               # 110 diretórios de fontes/crawlers (bndes, cnpq, grants_gov, china_*, japan_*, ...)
    │   │
    │   └── V2/                                    # ★ Backend V2 (fundação offline paralela — M0 a M3.2)
    │       ├── pyproject.toml / uv.lock           # Manifesto Python >=3.11 + Pydantic V2
    │       ├── src/editalfinder_v2/               # 46 arquivos .py (domain/, dataset_m30.py, extraction_m31/, evaluation_m32/)
    │       ├── tests/                             # 62 arquivos .py (52 test_*.py — 2.165 testes)
    │       ├── supabase/migrations/               # 2 migrations candidatas V2 (schema 12 tabelas + seeds)
    │       ├── data/                              # Corpus congelado M3.0 (m3/), execuções M3.1 (m31/), avaliação M3.2 (m32/)
    │       ├── audit/field-mapping/               # Auditoria de campos V1 -> V2
    │       ├── docs/v2/                           # 24 especificações, oráculos e revisões
    │       └── EDITALFINDER_V2_*.md               # Relatórios de resultados e revisões independentes (M2.1–M3.2)
    │
    └── frontend/
        ├── index.html, script.js, style.css, ...  # Protótipo HTML/JS legado (não utilizado)
        ├── docs/                                  # 8 docs de auditoria/MVP antigos
        └── EditalFinder-React/                    # ★ Aplicação principal (React 19 + Vite 8 + Tauri 2)
            ├── src/
            │   ├── pages/                         # 15 páginas (Dashboard, Editais, Radar, Consultor, Concursos, Portais, ...)
            │   ├── components/                    # UI por domínio (admin, consultor, dashboard, radar, feedback, help, layout, ...)
            │   ├── contexts/                      # AuthContext, SettingsContext, AppFeedbackContext, AppHelpContext
            │   ├── hooks/                         # 7 hooks customizados
            │   ├── services/                      # Supabase, feeds, favoritos, match, PDF/pré-cadastro, feedback
            │   ├── workers/                       # radarMatchWorker.js
            │   ├── router/                        # index.jsx, ProtectedRoute, withAppErrorBoundary
            │   ├── config/                        # env.js, routerBase.js, appVersion.js, theme.js
            │   ├── utils/                         # Utilitários por domínio (edital, radar, consultor, export, security, ...)
            │   └── styles/
            ├── src-tauri/                         # Shell desktop Rust/Tauri 2 (tauri.conf.json, Cargo.toml, src/)
            ├── tests/e2e/                         # 13 specs Playwright + 4 helpers
            ├── qa/                                # Orquestrador qa:local, geradores de relatório e smoke Windows (pywinauto)
            ├── docs/                              # 37 docs técnicos (FRONTEND 1.1–1.2B, SECURITY 1.0–1.2, QA 1.1–1.3C)
            ├── archive/                           # Referência arquivada do antigo Workspace Científico
            ├── playwright.config.js
            ├── vite.config.js
            ├── package.json
            └── .env.example
```

---

# 4. Banco de dados (V1 em staging vs proposta V2)

## 4.1 Schema V1 atual (Supabase staging)

**Motor:** Supabase PostgreSQL 15+ com extensão `pgcrypto`. Sem SQLite.

| Conceito | Estado confirmado em staging (`schema_current.sql`) |
|----------|-----------------------------------------------------|
| Tabelas expostas (13) | `edital` (107 cols), `noticia` (34), `pesquisa` (37), `edital_anexo` (13), `edital_extra_campo` (11), `carga_execucao` (30), `edital_historico` (13), `cliente` (30), `usuario` (8), `edital_favorito` (21), `edital_feedback` (13), `concurso_selecao` (35), `portal_estrategico` (44) |
| Views expostas (11) | `vw_editais_front`, `vw_editais_admin`, `vw_editais_favoritos_front`, `vw_noticias_front`, `vw_pesquisas_front`, `vw_concursos_front`, `vw_concursos_admin`, `vw_vestibulares_front`, `vw_fornecedores_front`, `vw_investimentos_front`, `vw_portais_estrategicos_admin` |
| PK / Dedup de `edital` | PK `id_edital` (`bigint`), dedup `link UNIQUE NOT NULL` |
| PK de `noticia` / `pesquisa` | `id` (`uuid`), `link UNIQUE` |
| Dedup de `concurso_selecao` | `UNIQUE (fonte, link)` |
| Organização em `edital` | Coluna textual **`orgao_responsavel`** (não existe `organizacao_responsavel`); `id_organizacao` existe como `bigint` sem tabela destino |
| Links canônicos em `edital` | `link`, `pdf_url`, `link_inscricao`, `url_detalhe` *(não usar `url_edital`, `url_pdf`, `inscricao_url`, `url_inscricao`)* |
| Limitação da view | `vw_editais_front` **não** expõe `orgao_responsavel` nem `id_organizacao` |

**Migration pós-auditoria (03/06):**

- `Projeto/backend/migrations/20260610_security_1_0b_edital_admin_write_policy.sql` — cria/atualiza `current_app_user_id()` e `current_app_user_is_admin()` (`SECURITY DEFINER`), habilita RLS em `public.edital`, cria policies `edital_admin_select`, `edital_admin_insert` e `edital_admin_update` para `authenticated` admin, concede `SELECT/INSERT/UPDATE` a `authenticated` e revoga `INSERT/UPDATE` de `anon`.

**Tabelas / colunas ainda AUSENTES no staging (sem migration em `backend/migrations/`):**

- `public.organizacao` — continua ausente no PostgREST (tanto o `CORE/loader.py` quanto o `EditalForm.jsx` hoje degradam graciosamente sem ela).
- `public.app_feedback` — apenas proposta em `backend/docs/sql/CREATE_APP_FEEDBACK.sql` (o frontend passou a usar Gmail Web Compose / `mailto:` / fila local).
- `public.edital_backend_enrichment_shadow` e colunas analíticas B9–10.1 (`actionability_type`, `is_noise`, `validade_status`, `quality_score`) — continuam somente em Python / propostas SQL (`PROPOSAL_BACKEND_ENRICHMENT_COLUMNS.sql`).

## 4.2 Schema candidato V2 (`Projeto/backend/V2/supabase/migrations/`)

Duas migrations SQL candidatas já desenhadas para o futuro backend V2 (ainda **não** conectadas ao runtime Python nem ao frontend):

- `20260717_000001_editalfinder_v2_initial_schema.sql`: modelo normalizado com **12 tabelas** (`fonte`, `organizacao`, `tipo_oportunidade`, `tipo_recurso`, `area`, `execucao_coleta`, `item_coletado`, `item_oportunidade`, `oportunidade`, `oportunidade_identificador`, `oportunidade_localizacao`, `oportunidade_area`), UUIDs, padrões ISO-3166-1 alpha-2 e ISO-4217, relacionamento N:N entre itens coletados e oportunidades, CHECKs rígidos e RLS.
- `20260718_000002_editalfinder_v2_initial_seeds.sql`: seeds iniciais com UUIDs estáveis (`tipo_oportunidade`, `tipo_recurso`, `area` e fontes piloto, excluindo fontes chinesas e japonesas do MVP V2).

---

# 5. Backend V1 — Pipeline operacional (Python)

## 5.1 Orquestração (`main.py`) e segurança operacional

`Projeto/backend/main.py` (1.333 linhas) é a CLI orquestradora com subcomandos: `status`, `list-readiness`, `daily` (`--dry-run` / `--apply-staging`), `apply-edital`, `apply-news`, `apply-portais`, `validate-staging`, `detect-residues` e `clean-staging` (`credito_onda_a` ou `removed_items`).

**Política de segurança operacional:**

- `dry-run` obrigatório antes de `apply`;
- produção bloqueada por padrão (aborta se `EDITALFINDER_ENV` for `production`/`prod`);
- escrita em staging exige `EDITALFINDER_ENV in ("staging", "local")`, `SUPABASE_URL`, service key e `EDITALFINDER_ALLOW_STAGING_APPLY=true`;
- limpeza usa desativação lógica (`ativo = false`), evitando `DELETE`/`TRUNCATE`.

## 5.2 Núcleo `Projeto/backend/CORE/` (63 módulos `.py`)

| Grupo | Principais arquivos | Função |
|-------|---------------------|--------|
| Persistência | `db.py`, `loader.py` | Carrega `.env.*`, instancia `supabase-py`, executa upsert (`on_conflict=link`) em `edital`, `edital_anexo`, `edital_extra_campo`, `edital_historico`, `noticia`, `pesquisa`; lookup em `organizacao` opcional |
| Transformação | `transformer.py` (3.515 linhas), `schema.py`, `merge_utils.py`, `data_cleaning.py`, `pdf_enrichment.py`, `date_parser.py`, `deadline_normalizer.py`, `deadline_backfill.py`, `finance_parser.py` | Normaliza JSONs das fontes em `CORE/transformer/*_standardized.json`, extrai PDFs (`pypdf`), sanitiza datas/valores/arrays para PostgreSQL |
| Roteamento e qualidade | `content_routing.py`, `taxonomy_filtros.py`, `noise_classifier.py`, `validity_resolver.py`, `opportunity_classifier.py`, `opportunity_enricher.py`, `opportunity_gate.py`, `item_quality.py`, `quality_score.py`, `editais_visibility.py`, `link_health.py`, `official_link_only.py` | Separa `edital` vs `noticia` vs `pesquisa`, aplica filtros/taxonomia e classificadores B9–10.1 (dry-run/auditoria) |
| Recrawl controlado | `bndes_*`, `doe_arpae_*`, `grants_*`, `source_access_utils.py` | Fluxos específicos de saneamento e backfill controlado |

## 5.3 Configuração, fontes, scripts e Edge Functions

- **`config/source_readiness.json`:** curadoria de **108 fontes** — **54** `ready`, **36** `ready_with_notes`, **8** `needs_manual_review` e **10** `blocked`.
- **`config/pipeline_sources.json`:** usa `ready ∪ ready_with_notes` no daily e 4 waves ativas de notícias/pesquisas (`nasa_news`, `darpa_news`, `iaea_news_publications`, `eurekalert_science_filtered`).
- **`config/news_research_sources.json`:** catálogo com regra `no_edital_from_news_module: true` e fontes como NASA, DARPA, IAEA, EurekAlert, DefesaNet, BRISA, Exército Brasileiro, SOFTEX, ITA, CAPES, F-35, Lockheed Martin, MCTI, War.gov/DoD, NATO, AFRL/AFMC.
- **110 pastas de fontes em `Projeto/backend/<fonte>/`:**
  - Fomento/C&T BR (`finep`, `cnpq`, `capes`, `embrapii`, `fapesp`, `fapemig`, `fapergs`, `fapesc`, `fappr`, `confap`, `abdi`, `aneel`, `anp`, `petrobras`, `pncp`, `mcti`, `softex`, etc.);
  - Crédito e bancos (`bndes`, `bnb`, `bdmg`, `brde`, `badesul`, `agerio`, `desenvolve_sp`, `banco_da_amazonia`, `caixa`, `bid_lab`, `caf`, `fonplata`);
  - Defesa e aeroespacial (`amazul`, `compras_defesa`, `defesa`, `marinha`, `pncp_defesa`, `dcta_ita_iae`, `afwerx`, `darpa_opportunities`, `diu`, `dod_sbir_sttr`, `european_defence_fund`, `iarpa`, `nato_diana`);
  - Internacionais EUA/UE/UK (`grants_gov`, `doe_arpae`, `nsf`, `sam_gov`, `horizon_europe`, `eic`, `eit`, `erc`, `esa_osip`, `esa_star`, `eureka_network`, `eurostars`, `innovate_uk`, `ukri_funding`, `wellcome`);
  - Ásia: **12** fontes `china_*` e **19** fontes `japan_*`;
  - Portais de fornecedores (`bae_systems_suppliers`, `general_dynamics_suppliers`, `lockheed_martin_suppliers`, `rheinmetall_suppliers`, `thales_suppliers` → `portal_estrategico`).
- **`concursos/` (20 crawlers + `common.py` + `fgv_edital_dates.py`):** bancas (`pci_concursos`, `cebraspe`, `fgv`, `fcc`, `aocp`, `avancasp`, `consulplan`, `fundatec`, `ibfc`, `legalle`, `objetiva`, `quadrix`, `vunesp` stub), vestibulares (`fuvest`, `comvest`, `coperve`, `ufrgs`), militares (`ime`, `ita`) e residências (`embarcatech`), carregados em `concurso_selecao` via `scripts/load_concursos_selecao.py`.
- **`scripts/` (112 arquivos `.py`):** loaders (`load_ready_sources.py`, `load_news_research_sources.py`, `load_portais_estrategicos.py`, `load_concursos_selecao.py`), ~25 scripts `audit_*.py`, validações pós-carga (`validate_full_staging_after_daily.py`, `validate_database_after_load.py`, etc.), recrawls/backfills, shadow payload e utilitários (`generate_schema_current_docs.py`, `security_1_0b_rls_checklist.py`).
- **`supabase/functions/` (Deno/TS):**
  - `send-app-feedback-email/index.ts` (+ `_shared/appFeedbackEmailLogic.js` e teste unitário): implementação completa de envio de e-mail via **Resend** (`RESEND_API_KEY`).
  - `report-edital-feedback/index.ts`: esqueleto com inserção em `edital_feedback` via `service_role`, ainda com `TODO` de validação JWT e envio real de e-mail.

---

# 6. Backend V2 — Nova fundação paralela (`Projeto/backend/V2/`)

## 6.1 Motivação e fronteiras

O **Backend V2** nasceu da auditoria `V2/FIELD_MAPPING_AUDIT.md`, que identificou problemas estruturais no modelo V1 (aliases inconsistentes, `id_organizacao` global ausente, mistura de escopos geográficos, datas ambíguas e ausência de rastreabilidade/proveniência por campo). Em vez de remendar o Legacy, a V2 reconstrói o domínio do zero em paralelo, **sem importar código nem registros do Legacy**.

**Estado operacional atual:** fundação **estritamente offline**. Não possui crawlers ativos, acesso de rede, banco conectado, persistência, chamadas LLM, autenticação, merge automático ou promoção para produção.

## 6.2 Estrutura do pacote `editalfinder_v2` (46 arquivos `.py`)

| Módulo | Conteúdo | Responsabilidade |
|--------|----------|------------------|
| `domain/` (28 arquivos) | `models.py`, `policies.py`, `safety.py`, `validation.py`, `identity_*`, `url_identity.py`, `temporal_*`, `geography_*`, `financial_*`, `organization_*`, `taxonomy_*`, `integration*` | Contratos `schema_version=2`, `validate()`, `RawSnapshot`, `DocumentUnit` (RFC 6901), identidade/URL, normalizadores semânticos puros, integração e orçamento de memória/saída (64 MiB) |
| `dataset_m30.py` | Validador/CLI | Integridade do corpus congelado M3.0 (`m3.0-pilot-v1`) |
| `extraction_m31/` (9 arquivos) | `reader.py`, `structure.py`, `rules.py`, `models.py`, `pipeline.py`, `run.py`, `evaluate.py` | Extrator determinístico offline sobre documentos reais congelados (HTML e texto de PDF) com verificação de evidências/witnesses |
| `evaluation_m32/` (8 arquivos) | `inputs.py`, `alignment.py`, `fields.py`, `engine.py`, `reviews.py`, `reporting.py` | Motor independente de avaliação semântica (alinhamento geométrico many-to-many, ledger de erros, fila de adjudicação e probes diagnósticos) |

## 6.3 Progresso das milestones da V2

| Milestone | Escopo | Estado atual |
|-----------|--------|--------------|
| **M0 / Schema** | Auditoria V1, `DECISIONS_V1.md`, migrations candidatas (`000001`, `000002`) | Concluído como design/SQL candidato (sem deploy conectado ao runtime) |
| **M1 / M1.1 / M1.1a** | Contratos `schema_version=2`, `validate()`, RFC 6901, `promotable` sempre `False`, remoção de autoridade implícita de `manual_review`, `report_digest` completo | **READY (offline)** |
| **M2.1** | Contratos de identidade, canonicalização conservadora de URL e comparação determinística | **READY (offline)** |
| **M2.2a / M2.2a.1** | Normalização semântica temporal e geográfica pura e auditável | **READY (offline)** |
| **M2.2b** | Normalizadores financeiro, organizacional e taxonômico | **READY (offline)** |
| **M2.3a / M2.3a.1 / M2.3b / M2.3c** | Integração `integrate()`, orçamento de 64 MiB, consistência entre subsistemas e validação E2E offline do pipeline estruturado | **READY (offline)** |
| **M2.3d / M2.3d.1** | Auditoria M2.3d bloqueou 2 bugs (`F01` overflow UTC e `F03` metadados em envelopes aninhados); corrigidos em M2.3d.1 | **READY (offline)** (adiados não-bloqueantes: `M23D-F02` e `M23D-F04`) |
| **M3.0** | Corpus piloto congelado (`data/m3/`): **28 documentos reais** (26 HTML, 2 PDF; BNDES, CNPq, BRDE, Criatec 4, MCTI, Finep), **33 registros** (13 crédito, 12 fomento, 8 investimentos; 95 evidências) — todos `provisional` (9 `uncertain`) | **READY condicional (preparação técnica offline)**; sem ground truth humano autenticado |
| **M3.1** | Extrator determinístico `m31-deterministic-v2` (`data/m31/run-v2/`): 28/28 docs, 0 falhas operacionais, 1.649 segmentos, 332 campos, 1.413 abstenções, 719/719 witnesses válidas | **READY como baseline experimental offline**; ponte M3→M1/M2 não implementada |
| **M3.2** | Avaliação semântica (`data/m32/`): 32/33 refs com overlap (0 fronteira exata, 26 sobresegmentadas), 27/127 match literal de campos, 93 casos em `error_cases.json`, 60 itens em `review_queue.json`, backlog M3.3 | **READY apenas para avaliação offline exploratória** (2.165 testes verdes); **M3.3 não iniciada** |

## 6.4 O que falta na V2 para substituir a V1

1. **M3.3 (backlog B01–B08 em `V2/data/m32/improvement_backlog.md`):** associação de valores financeiros ao sujeito/cláusula correta (P0), distinção entre negócio concluído vs pista de programa (P0), adjudicação humana real + corpus holdout independente (P0), melhoria de fronteiras/hierarquia/datas (P1).
2. **Ponte M3 → M1/M2:** mapeamento autorizado de offsets textuais para `DocumentUnit`/RFC 6901 e contexto de execução/fonte.
3. **Camadas de produção ausentes:** adaptador autenticado de revisão humana (hoje `validate()` nunca emite `ACCEPTED` nem `promotable=True`), crawlers V2, loader/persistência no Supabase V2, views públicas V2, Auth/RLS e integração no frontend.

---

# 7. Frontend (React 19 + Vite 8)

## 7.1 Raiz legada vs app principal

- `Projeto/frontend/` (raiz): contém protótipo estático legado (`index.html`, `dashboard.html`, `cadastros.html`, `script.js`, `style.css` e um `.zip` de backup) **fora de uso**.
- `Projeto/frontend/EditalFinder-React/`: aplicação ativa em produção/staging (Web + Tauri).
- Código inativo remanescente dentro de `src/`: `src/pages/ScientificWorkspace.jsx`, `src/context/ScientificWorkspaceContext.jsx`, `src/components/scientific/` (29 arquivos) e `src/utils/scientific/` continuam no disco, embora `/workspace-cientifico` redirecione para `/dashboard`.

## 7.2 Rotas, proteção e RBAC

Configuração em `src/router/index.jsx`, `src/router/ProtectedRoute.jsx` e `src/permissions.js`:

- **Perfis RBAC (`public.usuario`):**
  - `ADMIN` (nível 1): acesso total, CRUD de editais/usuários/clientes, vê todos os clientes;
  - `CONSULTOR` (nível 2): `canViewCadastros`, `canCreate`, `canEdit` (sem `canDelete` nem `canManageUsers`), acesso restrito aos próprios clientes (`id_usuario`);
  - `FUNCIONARIO` (nível 3): somente leitura.
- **Rotas principais:** `/login`, `/auth/callback`, `/dashboard`, `/editais`, `/edital/:id`, `/cadastros` (`canViewCadastros`), `/radar-fomento`, `/workspace-consultor` (`canViewCadastros` + feature flag), `/noticias`, `/pesquisas`, `/portais-estrategicos`, `/concursos`, `/indice` (oculto salvo `VITE_ENABLE_INDICE=true`).
- Todas as rotas são encapsuladas por `withAppErrorBoundary`.

## 7.3 Integração de dados (frontend ↔ Supabase)

| Módulo / Serviço | Arquivo principal | Tabela / View | Observações atuais |
|------------------|-------------------|---------------|--------------------|
| Cliente Supabase | `services/supabaseClient.js` | Auth + PostgREST | Chave `anon`, `flowType: 'implicit'`, `detectSessionInUrl: !IS_TAURI_BUILD` |
| Auth & Perfil | `services/authService.js`, `contexts/AuthContext.jsx` | `public.usuario`, Supabase Auth | Fallback demo/legado bloqueado fora de `DEV` |
| Editais (lista) | `services/editaisService.js`, `services/dataService.js` | `VITE_VIEW_EDITAIS` (`vw_editais_front`, fallback `edital`) | Paginação de 1000 linhas + `editalRowMapper.js` + `filterPublicVisibleEditais()` (oculta duplicatas defensivamente) |
| Editais (detalhe) | `utils/edital/editalDetailLookup.js`, `pages/EditalDetalhes.jsx` | `edital` (`.maybeSingle()`) → fallback `vw_editais_front` + `edital_anexo` | Anexos via `Promise.allSettled` (`getAnexosByEditalSafe`), não quebra a tela |
| Editais (Admin CRUD) | `services/dataService.js`, `components/admin/EditalForm.jsx`, `utils/admin/buildEditalWritePayload.js` | `public.edital` | Usa `orgao_responsavel` (texto) e `loadOrganizationsSafe()` (opcional); marca `extras.manual_entry=true`; falhas RLS viram rascunho local (`EditalSaveErrorPanel`) |
| Clientes | `services/dataService.js` | `public.cliente` | Isolamento por `id_usuario` para não-admins |
| Favoritos | `services/favoritosService.js`, `hooks/useEditalFavorites.js` | `edital_favorito`, `vw_editais_favoritos_front` | Soft-delete (`ativo: false`), reativação e alertas de prazo (`1/3/7/15/30` dias) |
| Notícias / Pesquisas | `noticiasService.js`, `pesquisasService.js`, `FeedListaPage.jsx` | `vw_noticias_front`, `vw_pesquisas_front` | Layout compartilhado, export PDF e XLSX (`exceljs`) |
| Portais Estratégicos | `portaisEstrategicosService.js`, `PortaisEstrategicosPage.jsx` | `vw_fornecedores_front`, `vw_investimentos_front` | Abas separadas de `edital` |
| Concursos | `concursosService.js`, `ConcursosPage.jsx` | `vw_concursos_front`, `vw_vestibulares_front` | Paginação de 800 linhas + filtros client-side |
| Radar de Fomento | `RadarFomento.jsx`, `useRadarMatches.js`, `matchService.js`, `workers/radarMatchWorker.js` | `vw_editais_front` + `cliente` | Pré-filtro de ruído, execução em Web Worker (fallback em chunks), cache em sessão, lista virtualizada (`react-window`) |
| Workspace Consultor | `ConsultorWorkspace.jsx`, `useConsultorWorkspace.js` | `cliente` + views + favoritos + `localStorage` | Plano de ação, oportunidades acompanhadas, timeline e resumos de pré-cadastro salvos em `localStorage` |
| Pré-cadastro + PDF | `ProjetoPrecadastroForm.jsx`, `services/precadastroProjetoPdf.js` | `localStorage` (sem tabela no banco) | Assistente multi-abas com geração de PDF A4 estruturado |
| Export PDF / XLSX | `pdfExportService.js`, `utils/export/spreadsheetExport.js` | Dados carregados em memória | PDF paisagem com larguras fixas + coluna Status; XLSX via `exceljs` com proteção contra formula injection |
| Feedback Edital | `editalFeedbackService.js` | `VITE_EDITAL_FEEDBACK_ENDPOINT` → `public.edital_feedback` | Exige usuário autenticado com `id_usuario` |
| Feedback App | `appFeedbackService.js`, `AppFeedbackContext.jsx` | Gmail Web Compose → `mailto:` → `localStorage` | Não depende da tabela `app_feedback`; captura erros globais e inclui severidade/contexto |
| Links externos | `ExternalActionButton.jsx`, `utils/externalActions/openExternalUrl.js`, `officialEditalUrl.js` | — | Usa `@tauri-apps/plugin-opener` no Tauri e `window.open` na web; canonicaliza URLs Grants.gov |

**Roteamento Web vs Desktop:**

- **Web:** `base: '/editalfinder/'`, `BrowserRouter` com basename `/editalfinder`, `npm run build` gera `dist/404.html` para suporte SPA no GitHub Pages (`npm run deploy`).
- **Desktop (Tauri):** `npm run build:tauri` define `base: './'`, `VITE_TAURI=1` e usa `HashRouter`.

---

# 8. Desktop (Tauri 2 / Windows EXE) e Releases

| Item | Detalhe |
|------|---------|
| Tecnologia | Tauri 2 (`2.11.2`, Rust 2021) + WebView2 Windows |
| Identificador / versão | `com.editalfinder.desktop`, versão `0.1.0` (`src-tauri/tauri.conf.json`, injetada via `VITE_APP_VERSION`) |
| Plugins Rust (`src-tauri/src/lib.rs`) | `tauri-plugin-opener` (links externos e `mailto:` fora da WebView), `tauri-plugin-log` + DevTools em debug |
| Bundle | Instalador NSIS (`targets: ["nsis"]`), janela 1280×800, `security.csp: null` |
| Scripts | `npm run desktop:dev`, `desktop:build`, `desktop:release` (roda `npm test` → `desktop:build` → `Projeto/scripts/create_desktop_release.py`) |
| Artefatos de release | `Projeto/releases/EditalFinder_v{ver}_Windows_x64_Setup.exe`, opcional `Portable.exe`, `README_RELEASE_v{ver}.txt`, `SHA256SUMS_v{ver}.txt` (arquivos binários no `.gitignore`) |
| Requisitos e limitações | Requer internet (usa o mesmo Supabase); **sem assinatura digital** (aviso SmartScreen no Windows); **auto-update não implementado** (apenas plano em `DESKTOP_AUTO_UPDATE_PLAN.md`) |

O executável Windows é o shell Tauri envolvendo o frontend React compilado — **não** empacota o backend Python.

---

# 9. Variáveis de ambiente

### Frontend (`Projeto/frontend/EditalFinder-React/.env.local` — ver `.env.example`)

| Variável | Uso |
|----------|-----|
| `VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY` | Conexão Supabase browser-only (RLS; nunca usar `service_role`) |
| `VITE_APP_ENV`, `VITE_APP_NAME`, `VITE_PUBLIC_SITE_URL`, `VITE_AUTH_CALLBACK_URL`, `VITE_SUPPORT_EMAIL` | Ambiente, callbacks de Auth e e-mail de suporte |
| `VITE_VIEW_EDITAIS`, `VITE_VIEW_NOTICIAS`, `VITE_VIEW_PESQUISAS`, `VITE_VIEW_FORNECEDORES`, `VITE_VIEW_INVESTIMENTOS`, `VITE_VIEW_CONCURSOS`, `VITE_VIEW_VESTIBULARES`, `VITE_VIEW_EDITAIS_FAVORITOS`, `VITE_TABLE_EDITAL_FAVORITO` | Nomes de views/tabelas consumidas |
| `VITE_ENABLE_RADAR`, `VITE_ENABLE_CONCURSOS`, `VITE_ENABLE_PORTAIS_ESTRATEGICOS`, `VITE_ENABLE_CONSULTOR_WORKSPACE`, `VITE_ENABLE_EDITAL_FAVORITOS`, `VITE_ENABLE_INDICE`, `VITE_ENABLE_SCIENTIFIC_AI`, `VITE_ENABLE_DEBUG_PIPELINE` | Feature flags da UI |
| `E2E_USER_EMAIL`, `E2E_USER_PASSWORD`, `E2E_BASE_URL`, `E2E_ALLOW_WRITE_TESTS`, `QA_NO_WEBSERVER` | Somente para execução da suíte Playwright E2E |

### Backend V1 (`Projeto/backend/.env.staging` — ver `.env.staging.example`)

| Variável | Uso |
|----------|-----|
| `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY` (ou `SUPABASE_KEY`) | Leitura/escrita de cargas e auditorias (nunca expor no Vite) |
| `EDITALFINDER_ENV` | `staging` ou `local` (`production`/`prod` bloqueado) |
| `EDITALFINDER_ALLOW_STAGING_APPLY` | Gate explícito (`true`) para escrita no banco |
| `EDITALFINDER_EXTENDED_SCHEMA` | Espelhamento de colunas estendidas no `CORE/loader.py` |

### Edge Function (`send-app-feedback-email`)

- `RESEND_API_KEY` (e remetente/destinatário configurados na função).

### Backend V2 (`Projeto/backend/V2/`)

- **Não utiliza `.env` nem credenciais** (execução 100% offline).

---

# 10. Testes, QA automatizado e CI

| Camada | Comando / Local | Cobertura atual |
|--------|-----------------|-----------------|
| **Backend V1 (pytest)** | `cd Projeto/backend && python -m pytest tests/` | **47 arquivos `test_*.py`** (CORE, classificação, prazos, loader, 18 testes de crawlers de concursos/vestibulares/militares, migration RLS `1.0B`) |
| **Backend V2 (pytest + lint + tipos)** | `cd Projeto/backend/V2` → `pytest`, `ruff check src tests`, `ruff format --check src tests`, `mypy src` | **52 arquivos `test_*.py` / 2.165 testes** + `ruff` + `mypy --strict` (46 módulos) |
| **Frontend Unit/Integração (`node:test`)** | `cd Projeto/frontend/EditalFinder-React && npm test` | **29 arquivos `.test.js`** (Radar, links externos, payload manual, RLS, visibilidade/status, feedback, PDF, `exceljs`, QA utils e `_shared/appFeedbackEmailLogic.test.js`). *(Obs.: `concursosFilters.test.js` e `radarCatalogPrefilter.test.js` existem no disco fora da lista do `package.json`)* |
| **Frontend Web E2E (Playwright)** | `npm run e2e` (`playwright.config.js`, `tests/e2e/`) | **13 specs** em projetos `public`, `auth-setup` e `authenticated` (smoke, dashboard, radar, cadastros, detalhe, filtros, status, export, grants links, links externos, reportar problema) |
| **Pipeline QA local** | `npm run qa:local` (`qa/run-local-qa.mjs`) | Encadeia `npm test` → `npm run build` → `npm run e2e` e gera `qa/artifacts/qa_results.json` e `qa_summary_latest.md` |
| **Windows Desktop Smoke (opt-in)** | `qa/windows_desktop_smoke.py` (`pywinauto`, `qa/requirements.txt`) | Abre `editalfinder.exe` e tira screenshots (limitação: UIA não inspeciona DOM dentro do WebView2). Camada `tauri-driver` ainda não configurada |
| **CI GitHub Actions** | [`Projeto/.github/workflows/qa.yml`](../.github/workflows/qa.yml) | Roda `npm run qa:local` em `ubuntu-latest` (Node 22, modo estritamente read-only sem `E2E_ALLOW_WRITE_TESTS`) em `push`/`pull_request` e publica `qa_summary_latest.md` + artefatos (14 dias) |
| **Frontend Lint** | `npm run lint` | **Falha atualmente:** ESLint 9 instalado sem arquivo `eslint.config.js` na raiz do app React |

---

# 11. Inventário de bugs, correções aplicadas e pontos de atenção atuais

## 11.1 Evolução dos 8 itens registrados na auditoria de 2026-06-03

| # | Sintoma registrado em 2026-06-03 | Status atual no código | Como foi tratado |
|---|----------------------------------|------------------------|------------------|
| 1 | Botão "Abrir edital" sem efeito (Web/Tauri) e falha em `/edital/:id` | **Corrigido no código** (`1.1A`, `1.1F-DETALHE`, `1.1G`) | `ExternalActionButton` + `openExternalUrl` (`@tauri-apps/plugin-opener` no Tauri, `window.open` na web), canonicalização Grants.gov (`officialEditalUrl.js`) e `lookupEditalForDetail` com `.maybeSingle()`, fallback em view e anexos via `Promise.allSettled` |
| 2 | Radar: botões "Inscrição" e "PDF" sem efeito | **Corrigido no código** (`1.1A`, `1.1G`) | `CardEditalRadar.jsx` migrado para `resolveActionLinks(edital)` + `ExternalActionButton` |
| 3 | Export PDF de editais/filtros desconfigurada | **Corrigido no código** (`1.1D`, `1.2B`) | `exportEditaisToPdf` em A4 paisagem com larguras fixas (`EDITAIS_PDF_COLUMN_STYLES`), resumo de filtros, paginação e coluna **Status** |
| 4 | Cadastro de edital exigia "Organização Responsável" (`organizacao` ausente) | **Corrigido no código** (`1.1B`, `1.1F`, `1.1I`, `SECURITY 1.0B`) | `EditalForm.jsx` usa `orgao_responsavel` (texto opcional) + `loadOrganizationsSafe()`; falhas RLS preservadas em rascunho local (`EditalSaveErrorPanel`); migration RLS admin criada (`20260610_*`) |
| 5 | Reportar problema: modal OK, envio falhava (`app_feedback` ausente) | **Corrigido no código** (`1.1C`–`1.1C.5`) | Fluxo principal migrado para Gmail Web Compose (`Suporte.EditalFinder@gmail.com`) com fallback `mailto:` e fila local (`localStorage`), sem depender de `app_feedback` |
| 6 | Planilha XLSX exportava via `xlsx` | **Atualizado / endurecido** (`SECURITY 1.2`, `1.2B`) | Substituído por `exceljs` em `spreadsheetExport.js` com sanitização contra formula injection e colunas de status |
| 7 | Notícias exportam OK | **Mantido** | PDF mantido (`exportLandscapeTablePdf`) e XLSX migrado para `exceljs` |
| 8 | Concursos carregam; validar "abrir edital" | **Migrado** (`1.1A`) | `ConcursoCard.jsx` usa `ExternalActionButton` para link principal e `link_edital` |

## 11.2 Pontos de atenção e dívidas técnicas atuais (2026-12-12)

*(Corrigidos na preparação de deploy: `SyntaxError` em `Projeto/backend/main.py` L1310–1312, healthcheck `test_read_connection()` em `Projeto/backend/CORE/db.py` trocado de `organizacao` para `edital`, e criado `Projeto/backend/requirements.txt`.)*

| Prioridade | Área | Descrição técnica |
|------------|------|-------------------|
| **Média** | Frontend (qualidade) | `npm run lint` falha por ausência de `eslint.config.js` (ESLint 9); além disso, 2 arquivos de teste (`concursosFilters.test.js`, `radarCatalogPrefilter.test.js`) não estão incluídos no script `npm test` |
| **Média** | Banco V1 (staging) | `schema_current.sql` (2026-06-03) antecede a migration `20260610_security_1_0b_*`; tabelas `organizacao`, `app_feedback` e colunas de enriquecimento B9–10.1 continuam sem migration oficial; `vw_editais_front` segue sem `orgao_responsavel` |
| **Média** | Frontend (persistência) | Pré-cadastro de projeto e controles operacionais do Workspace do Consultor (plano de ação, oportunidades acompanhadas, timeline) são persistidos apenas em `localStorage` (não sincronizam entre dispositivos/navegadores) |
| **Média** | Backend V2 (maturidade) | V2 está concluída até M3.2 **somente em modo offline exploratório** (corpus de 28 docs com rótulos provisórios, sem ground truth humano, sem ponte M3→M1/M2, sem crawlers/persistência/Auth); M3.3 ainda não iniciada |
| **Baixa** | Higiene do repositório | Arquivos/probes temporários na raiz de `Projeto/backend/` (`_probe_legalle*.py`, `_legalle_*`, `_quadrix_*`, `_t.html`, `_ime_probe/`, `_militar_probe/`), protótipo legado + `.zip` de ~27 MB em `Projeto/frontend/` e código inativo do Workspace Científico ainda dentro de `src/` |
| **Baixa** | Desktop Windows | Instalador NSIS sem assinatura digital (alerta SmartScreen) e sem auto-update implementado; `security.csp: null` no `tauri.conf.json` |

---

# 12. Documentação relacionada (índice)

| Documento | Tema |
|-----------|------|
| [`backend/docs/backend/DATABASE_CURRENT_SCHEMA.md`](../backend/docs/backend/DATABASE_CURRENT_SCHEMA.md) | Schema auditado V1 (staging) |
| [`backend/database/schema_current.sql`](../backend/database/schema_current.sql) | DDL de referência V1 |
| [`backend/migrations/20260610_security_1_0b_edital_admin_write_policy.sql`](../backend/migrations/20260610_security_1_0b_edital_admin_write_policy.sql) | RLS admin de escrita em `public.edital` |
| [`backend/docs/DAILY_PIPELINE.md`](../backend/docs/DAILY_PIPELINE.md) | Pipeline diário V1 (`main.py`) |
| [`backend/V2/docs/v2/MIGRATION_PLAN.md`](../backend/V2/docs/v2/MIGRATION_PLAN.md) | Plano de migração e arquitetura Backend V2 |
| [`backend/V2/FIELD_MAPPING_AUDIT.md`](../backend/V2/FIELD_MAPPING_AUDIT.md) | Auditoria de campos V1 que motivou a V2 |
| [`backend/V2/EDITALFINDER_V2_M32_RESULTADOS.md`](../backend/V2/EDITALFINDER_V2_M32_RESULTADOS.md) | Estado mais recente da V2 (M3.2) |
| [`backend/V2/data/m32/improvement_backlog.md`](../backend/V2/data/m32/improvement_backlog.md) | Backlog priorizado para M3.3 |
| [`DESKTOP_APP_WINDOWS.md`](DESKTOP_APP_WINDOWS.md) / [`DESKTOP_RELEASE_PROCESS.md`](DESKTOP_RELEASE_PROCESS.md) | Build e release Desktop Tauri / EXE |
| [`frontend/EditalFinder-React/docs/QA_AUTOMATION_GUIDE.md`](../frontend/EditalFinder-React/docs/QA_AUTOMATION_GUIDE.md) | Guia de QA automatizado (Unit + Playwright + CI) |
| [`frontend/EditalFinder-React/docs/SECURITY_1_2_REPLACE_XLSX_EXPORT_DEPENDENCY.md`](../frontend/EditalFinder-React/docs/SECURITY_1_2_REPLACE_XLSX_EXPORT_DEPENDENCY.md) | Migração `xlsx` → `exceljs` e segurança |
| [`frontend/EditalFinder-React/docs/FRONTEND_1_1C4_GMAIL_SUPPORT_FEEDBACK.md`](../frontend/EditalFinder-React/docs/FRONTEND_1_1C4_GMAIL_SUPPORT_FEEDBACK.md) | Fluxo atual de reporte de problemas |
| [`frontend/EditalFinder-React/docs/FRONTEND_1_2B_STATUS_FILTERS_EXPORT.md`](../frontend/EditalFinder-React/docs/FRONTEND_1_2B_STATUS_FILTERS_EXPORT.md) | Filtros de validade e export PDF/XLSX com status |

---

# 13. Divergências entre documentações do repositório e o estado real do código

| Documento | O que está desatualizado / divergente | Estado real observado no código |
|-----------|---------------------------------------|---------------------------------|
| `Readme.md` (raiz do repo) | Mostra `CORE/`, `scripts/` e `main.py` na raiz; manda instalar `CORE/requirements.txt` e criar `CORE/.venv`; omite `Projeto/`, V2, Concursos, Tauri e QA/Playwright | Tudo vive sob `Projeto/`; `requirements.txt` fica em `Projeto/backend/requirements.txt`; venv local está em `Projeto/.venv`; existem `backend/V2/`, `backend/concursos/`, `src-tauri/` e Playwright/CI |
| `Projeto/backend/README.md` | Lista `frontend/EditalFinder-React/` dentro de `backend/` e cita `requirements.txt` inexistente | Frontend fica em `Projeto/frontend/EditalFinder-React/` (irmão de `backend/`) |
| `Projeto/backend/V2/README.md` | Cabeçalho ainda diz `# Backend V2 — Milestone 2.2b` e `"M3 não foi iniciado"` | Código já avançou até **M2.3d.1, M3.0, M3.1 e M3.2** (2.165 testes) |
| `Projeto/backend/concursos/README.md` | Documenta apenas piloto PCI (`wave 1`) e stub Vunesp | Pasta já possui **20 crawlers** (bancas, vestibulares, militares, residências) + 18 arquivos de teste |
| `Projeto/frontend/docs/FRONTEND_MVP_STATUS.md` | Reflete o estado de 2026-05-10 (anterior à separação `/dashboard` vs `/editais`, ao `exceljs` e ao QA E2E) | Evoluções posteriores estão em `Projeto/frontend/EditalFinder-React/docs/` (37 docs) |
| Docs SQL legados (`schema_sql_completo.sql`, etc.) | Citam `id_noticia`/`id_pesquisa` `bigserial`, `organizacao_responsavel` e tabela `organizacao` obrigatória | PK de `noticia`/`pesquisa` é `id uuid`; coluna em `edital` é `orgao_responsavel`; `organizacao` não está exposta no staging |

---

# 14. Como manter este mapa atualizado

1. Ao alterar o schema V1 em staging, reexecutar introspecção: `python Projeto/backend/scripts/generate_schema_current_docs.py` e revisar `DATABASE_CURRENT_SCHEMA.md`.
2. Ao avançar a V2 (ex.: início da M3.3, ponte M3→M1/M2 ou deploy das migrations V2), atualizar a seção 6 e também o cabeçalho de `Projeto/backend/V2/README.md`.
3. Ao adicionar rotas, views ou feature flags no frontend, atualizar as seções 1, 7 e 9 com base em `src/router/index.jsx`, `src/components/layout/appNavigationConfig.js` e `src/config/env.js`.
4. Ao corrigir os itens pendentes da seção 11.2 (como a criação de `eslint.config.js` ou migrations pendentes), atualizar a tabela de pontos de atenção.
5. Nunca usar o frontend nem dumps SQL legados como fonte de verdade do schema — usar sempre `schema_current.sql` + `backend/migrations/`.

---

*Fim do mapa técnico — auditoria somente leitura atualizada em 2026-12-12.*
