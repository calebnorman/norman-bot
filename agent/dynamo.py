"""NormanOS DynamoDB persistence layer.

Manages user profiles and conversation context in the FamilyContext table.
Table schema: Partition Key = user_id (String).
"""

import logging
from typing import Any

import boto3
from botocore.exceptions import ClientError
from pydantic import BaseModel

logger = logging.getLogger(__name__)


class UserProfile(BaseModel):
    """User profile stored in DynamoDB.

    Attributes:
        user_id: Telegram user ID (string).
        first_name: User's first name.
        last_name: User's last name.
        preferences: User-specific settings.
        conversation_history: Recent conversation context.
    """

    user_id: str
    first_name: str = ""
    last_name: str = ""
    preferences: dict[str, Any] = {}
    conversation_history: list[dict[str, str]] = []


class DynamoStore:
    """DynamoDB client for FamilyContext table operations.

    Args:
        table_name: The DynamoDB table name.
        region_name: AWS region.
    """

    def __init__(self, table_name: str = "FamilyContext", region_name: str = "us-east-1") -> None:
        """Initialize the DynamoDB store.

        Args:
            table_name: DynamoDB table name.
            region_name: AWS region for the DynamoDB client.
        """
        self._table_name = table_name
        self._region_name = region_name
        self._client: Any = None

    def _get_table(self) -> Any:
        """Get or create the DynamoDB table resource.

        Returns:
            A boto3 DynamoDB Table resource.
        """
        if self._client is None:
            dynamodb = boto3.resource("dynamodb", region_name=self._region_name)
            self._client = dynamodb.Table(self._table_name)
        return self._client

    def get_user_profile(self, user_id: str) -> UserProfile:
        """Fetch a user profile from DynamoDB.

        Args:
            user_id: The user's Telegram ID.

        Returns:
            UserProfile object. Returns a default profile if not found.
        """
        try:
            table = self._get_table()
            response = table.get_item(Key={"user_id": user_id})
            item = response.get("Item")
            if item:
                logger.info("Loaded profile for user %s", user_id)
                return UserProfile(**item)
            logger.info("No profile found for user %s — using defaults.", user_id)
            return UserProfile(user_id=user_id)
        except ClientError as e:
            logger.error("DynamoDB get_item failed: %s", e)
            return UserProfile(user_id=user_id)

    def put_user_profile(self, profile: UserProfile) -> bool:
        """Write a user profile to DynamoDB.

        Args:
            profile: The UserProfile to persist.

        Returns:
            True if the write succeeded.
        """
        try:
            table = self._get_table()
            table.put_item(Item=profile.model_dump())
            logger.info("Saved profile for user %s", profile.user_id)
            return True
        except ClientError as e:
            logger.error("DynamoDB put_item failed: %s", e)
            return False

    def append_conversation(self, user_id: str, role: str, content: str, max_history: int = 20) -> None:
        """Append a message to a user's conversation history.

        Keeps only the last `max_history` messages to bound storage.

        Args:
            user_id: The user's Telegram ID.
            role: Message role ('user' or 'assistant').
            content: Message content.
            max_history: Maximum messages to retain.
        """
        profile = self.get_user_profile(user_id)
        profile.conversation_history.append({"role": role, "content": content})
        profile.conversation_history = profile.conversation_history[-max_history:]
        self.put_user_profile(profile)
