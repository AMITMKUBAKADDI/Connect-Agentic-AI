from app.providers.linkedin.authorized_api import AuthorizedLinkedInAPIProvider
from app.providers.linkedin.base import LinkedInProvider
from app.providers.linkedin.human_in_the_loop import HumanInTheLoopProvider


def get_linkedin_provider(mode: str = "human_in_the_loop") -> LinkedInProvider:
    if mode == "authorized_api":
        return AuthorizedLinkedInAPIProvider()
    return HumanInTheLoopProvider()


__all__ = [
    "AuthorizedLinkedInAPIProvider",
    "HumanInTheLoopProvider",
    "LinkedInProvider",
    "get_linkedin_provider",
]
