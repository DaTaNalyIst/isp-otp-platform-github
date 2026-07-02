"""User repository — re-exports from shared repository module."""
from app.repositories.otp_repository import UserRepository

__all__ = ["UserRepository"]
