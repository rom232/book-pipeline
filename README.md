# Book Pipeline

Pipeline para ingestão, estruturação e preparação de livros EPUB com foco em estudo, análise e processamento posterior (tradução, notas, etc).

O sistema é projetado para ser:

- determinístico
- modular
- robusto contra variações de EPUB
- independente de LLM na base

---

## Visão Geral

Fluxo principal:

```
EPUB
→ análise estrutural
→ extração de sections
→ limpeza de sections
→ seleção de corpus
→ geração de chunks
→ chunks/
```

Fluxo auxiliar (fallback):

```
EPUB
→ conversão para TXT
→ limpeza de TXT
```

---

## Pipeline

Arquivo principal:

```
pipeline.ps1
```

Etapas atuais:

```
1. Importar livro
2. Analisar EPUB
3. Extrair sections
4. Limpar sections
5. Selecionar corpus
6. Gerar chunks
7. Converter EPUB → TXT (fallback)
8. Limpar TXT (fallback)
```

Características:

- barra de progresso estável
- execução orquestrada via PowerShell
- chamadas Python encapsuladas
- controle de stdout (não quebrar UI)
- logs de erro persistentes

---

## Estrutura de Diretórios

Para cada livro:

```
books/<slug>/

├── source/
│   └── book.epub
│
├── analysis/
│   └── epub_structure.json
│
├── sections/
├── sections_clean/
│
├── selection/
│   ├── corpus_selection.json
│   └── corpus_selection_summary.json
│
├── corpus/
│
├── chunks/
│   ├── *.chunk.txt
│   ├── chunks_manifest.json
│   ├── chunks_summary.json
│
├── converted/
├── clean/
│
├── chapters/
├── notes/
├── final/
```

---

## Scripts

### analyze_epub.py

Analisa a estrutura interna do EPUB:

- metadata
- manifest
- spine
- TOC

Saída:

```
analysis/epub_structure.json
```

---

### extract_sections.py

Extrai conteúdo do EPUB baseado no spine:

- converte XHTML para texto
- classifica tipo de seção

Formato:

```
# section_type:
# bucket:
# spine_position:
# source_path:

conteúdo...
```

Saída:

```
sections/
```

---

### clean_sections.py

Limpa o corpo do texto preservando o cabeçalho técnico:

- remove ruído
- normaliza espaços e quebras
- corrige hifenização

Saída:

```
sections_clean/
```

---

### select_sections.py

Seleciona conteúdo relevante para formar o corpus.

Perfis disponíveis:

- core → apenas capítulos principais
- study → capítulos + prefácio + introdução (default)
- full → inclui apêndices e notas
- all → tudo

Saídas:

```
selection/
corpus/
```

---

### chunk_corpus.py

Divide o corpus em blocos menores (chunks).

Estratégia:

- baseada em caracteres (não tokens)
- respeita parágrafos
- fallback por tamanho
- overlap entre chunks

Configuração padrão:

```
max_chars = 4000
overlap_chars = 400
```

Saídas:

```
chunks/
chunks_manifest.json
chunks_summary.json
```

Formato de chunk:

```
# source_file:
# section_type:
# bucket:
# spine_position:
# source_path:
# chunk_index:
# chunk_total:
# char_start:
# char_end:

conteúdo...
```

---

### inspect_chunks.py

Ferramenta de auditoria dos chunks.

Analisa:

- tamanho (min, max, média, mediana)
- distribuição por tipo
- consistência de índices
- metadados obrigatórios
- chunks problemáticos
- sinais de overlap excessivo

Saídas:

```
chunks_inspection.json
chunks_inspection_summary.txt
```

---

### convert_epub.py

Fallback para converter EPUB usando ferramenta externa.

Utiliza:

```
ebook-convert (Calibre)
```

---

### clean_text.py

Limpa o TXT gerado no fallback.

---

### list_epubs.py

Busca interativa de EPUBs na biblioteca:

- indexa arquivos
- extrai metadata
- permite seleção via terminal

---

## Dependências

### Obrigatórias

- Python 3.10+
- PowerShell

### Externas

- Calibre (`ebook-convert`) → necessário para fallback TXT

### Opcionais

- rich → barra de progresso melhor na indexação

---

## Como Usar

1. Configure a variável de ambiente:

```
EPUB_LIBRARY=<caminho da sua biblioteca>
```

2. Execute o pipeline:

```
.\pipeline.ps1
```

3. Selecione o livro

4. Aguarde execução

---

## Saída Principal

Após rodar:

- corpus estruturado em `corpus/`
- chunks em `chunks/`
- fallback TXT em `clean/`

---

## Decisões Arquiteturais

### Estrutural > TXT

Antes:

```
EPUB → TXT → parsing
```

Agora:

```
EPUB → estrutura interna → sections → corpus → chunks
```

Motivo:

- mais robusto
- preserva semântica
- reduz heurística frágil

---

### Chunking sem tokenizer

- baseado em caracteres
- independente de modelo
- determinístico

---

### Separação de responsabilidades

Cada script faz uma única função:

- análise
- extração
- limpeza
- seleção
- chunking
- inspeção

---

### Fallback mantido

TXT continua existindo para:

- debug
- redundância
- compatibilidade futura

---

## Estado Atual

- pipeline completo e funcional
- corpus selecionável
- chunking implementado
- inspeção disponível
- pronto para integração com LLM

---

## Próximos Passos

- validação de qualidade dos chunks
- parametrização (controlada)
- tradução dos chunks
- reconstrução de capítulos
- geração de notas

---

## Regras do Projeto

- não quebrar o pipeline estável
- evitar acoplamento desnecessário
- manter comportamento determinístico
- controlar stdout
- validar antes de otimizar
- evitar dependência prematura de LLM

---

## Conclusão

O projeto saiu de um script simples para um pipeline estruturado.

A base agora é sólida e pronta para evolução.
