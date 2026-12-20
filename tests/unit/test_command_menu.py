"""Exercise Telethon serialization without contacting Telegram."""

from unittest.mock import AsyncMock, Mock

from telethon.tl.functions.bots import SetBotCommandsRequest
from telethon.tl.types import BotCommandScopeDefault

from handlers.commands import CommandHandlers


async def test_default_command_menu_serializes():
    handler = CommandHandlers.__new__(CommandHandlers)
    handler.client = AsyncMock(return_value=True)
    handler.logger = Mock()

    await handler.setup_bot_commands()

    handler.client.assert_awaited_once()
    request = handler.client.await_args.args[0]
    assert isinstance(request, SetBotCommandsRequest)
    assert isinstance(request.scope, BotCommandScopeDefault)
    assert request.lang_code == ""
    assert bytes(request)
    names = [entry.command for entry in request.commands]
    assert len(names) == len(set(names))
    assert {"start", "menu", "downloads", "status"} <= set(names)
    handler.logger.warning.assert_not_called()
