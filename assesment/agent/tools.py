"""
Tool definitions (Claude API tool-use schema).

Four tools cover the three query types:

search_knowledge_base  – semantic vector search for both text and tables
get_page_content       – deterministic page retrieval for citation verification
calculate              – safe AST-based math engine (no LLM arithmetic)
search_by_keyword      – exact/substring search across raw page text and tables
"""

TOOLS: list[dict] = [
    {
        "name": "search_knowledge_base",
        "description": (
            "Semantically search the Cyber Ireland 2022 report. "
            "Returns the most relevant passages with their page numbers. "
            "Use filter_type='table' when looking for structured numerical data "
            "such as regional breakdowns or firm counts."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Natural-language search query.",
                },
                "n_results": {
                    "type": "integer",
                    "description": "Number of results (default 6, max 12).",
                    "default": 6,
                },
                "filter_type": {
                    "type": "string",
                    "enum": ["text", "table"],
                    "description": (
                        "Optional. 'text' for narrative paragraphs; "
                        "'table' for tabular data. Omit to search both."
                    ),
                },
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_page_content",
        "description": (
            "Retrieve the full content (text + tables) of a specific page number. "
            "Use this to verify a fact or obtain an exact quote/citation once you "
            "know which page to look at."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "page_number": {
                    "type": "integer",
                    "description": "1-indexed page number to retrieve.",
                },
            },
            "required": ["page_number"],
        },
    },
    {
        "name": "calculate",
        "description": (
            "Evaluate a mathematical expression with guaranteed precision. "
            "ALWAYS use this tool for percentages, ratios, CAGR, or any arithmetic — "
            "never compute numbers mentally. "
            "Supported: +  -  *  /  **  sqrt()  log()  abs()  round()  pow()."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "expression": {
                    "type": "string",
                    "description": (
                        "A Python-compatible arithmetic expression. "
                        "Example: '(17000/7000)**(1/8) - 1'"
                    ),
                },
                "description": {
                    "type": "string",
                    "description": "Plain-English description of what is being calculated.",
                },
            },
            "required": ["expression", "description"],
        },
    },
    {
        "name": "search_by_keyword",
        "description": (
            "Exact keyword / substring search across all pages of the raw extracted text "
            "and tables. Use this to locate specific numbers, proper nouns, or phrases "
            "that a semantic search might miss. Returns page numbers and surrounding context."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "The exact phrase or number to search for.",
                },
                "case_sensitive": {
                    "type": "boolean",
                    "description": "Whether the search is case-sensitive (default false).",
                    "default": False,
                },
            },
            "required": ["keyword"],
        },
    },
]
