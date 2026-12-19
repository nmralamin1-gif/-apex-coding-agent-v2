from apex.core.config import settings
from apex.core.errors import ConfigurationError
from apex.providers.openai_compatible import (
    OpenAICompatibleProvider,
)
from apex.providers.router import ProviderRouter


def build_provider_router():
    router = ProviderRouter()

    if not settings.api_base_url:
        return router

    if not settings.validate_provider_url():
        raise ConfigurationError("Invalid provider configuration")

    provider = OpenAICompatibleProvider()

    router.register(
        "default",
        provider,
        default=True,
    )

    return router
