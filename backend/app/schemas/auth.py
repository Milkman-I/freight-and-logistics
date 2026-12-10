from pydantic import BaseModel


class CurrentUser(BaseModel):
    """Authenticated Supabase user extracted from a verified Bearer JWT."""

    id: str
    email: str = ""
