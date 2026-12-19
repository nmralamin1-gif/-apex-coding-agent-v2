import shlex


ALLOWED_FILTERS = {
    "type",
    "file",
    "path",
}

ALLOWED_TYPES = {
    "class",
    "function",
    "async_function",
}


class QueryParser:
    def parse(self, query):
        if not isinstance(query, str):
            raise ValueError("Query must be a string")

        query = query.strip()

        if not query:
            raise ValueError("Query cannot be empty")

        try:
            tokens = shlex.split(query)
        except ValueError as exc:
            raise ValueError("Invalid query syntax") from exc

        filters = {}
        terms = []

        for token in tokens:
            if ":" not in token:
                terms.append(token)
                continue

            key, value = token.split(":", 1)

            if key not in ALLOWED_FILTERS:
                terms.append(token)
                continue

            if not value:
                raise ValueError(f"Filter {key} requires a value")

            if key in filters:
                raise ValueError(f"Duplicate filter: {key}")

            if key == "type" and value not in ALLOWED_TYPES:
                raise ValueError("Unsupported symbol type")

            filters[key] = value

        return {
            "query": " ".join(terms),
            "filters": filters,
        }
