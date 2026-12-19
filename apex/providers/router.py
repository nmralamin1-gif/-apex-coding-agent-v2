from apex.core.errors import ConfigurationError
from apex.providers.base import BaseProvider


class ProviderRouter:

    def __init__(self):
        self._providers: dict[str, BaseProvider] = {}
        self._default: str | None = None

    def register(
        self,
        name: str,
        provider: BaseProvider,
        default: bool = False,
    ):
        if not name.strip():
            raise ConfigurationError("Provider name cannot be empty")

        self._providers[name] = provider

        if default or self._default is None:
            self._default = name

    def get(self, name: str | None = None) -> BaseProvider:
        selected = name or self._default

        if selected is None:
            raise ConfigurationError("No provider registered")

        provider = self._providers.get(selected)

        if provider is None:
            raise ConfigurationError(
                f"Provider not registered: {selected}"
            )

        return provider

    def available(self):
        return list(self._providers.keys())
