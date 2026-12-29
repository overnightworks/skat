import inspect
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Annotated, Protocol

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from skat.table.records import AddressedCommand, CommandKind
from skat.web.tables import COMMAND_RESPONSES, TABLES_PATH, TableAnswer, actor_of, command_answer

if TYPE_CHECKING:
    from skat.table.reacting import ReactionLog
    from skat.table.service import TableService
    from skat.web.presence import Presence

# A step with nothing to wait for is a plain function and hands back None.
type AfterAnswer = Callable[[Presence, TableAnswer], Awaitable[None] | None]


class RouteAdder(Protocol):
    """A route that registers itself on a router; it hides the route's command and request types, so a module lists
    routes of different kinds side by side."""

    def add_to(self, router: APIRouter, tables: TableService, presence: Presence, reactions: ReactionLog) -> None: ...


@dataclass(frozen=True)
class CommandRoute[C: AddressedCommand, R: BaseModel]:
    """The route `TABLES_PATH/{table_id}` plus `suffix` that runs `kind` on the command `command_of` maps from the
    path's table id and the request body; `then` follows a committed answer. The mapping's name, docstring and
    parameters are the route's, as a hand-written FastAPI endpoint's would be: FastAPI reads them off the mapping,
    which is the endpoint's dependency."""

    suffix: str
    kind: CommandKind[C]
    mark: dict[str, object]
    then: AfterAnswer | None
    command_of: Callable[[str, R], C]

    def add_to(self, router: APIRouter, tables: TableService, presence: Presence, reactions: ReactionLog) -> None:
        async def endpoint(
            command: Annotated[C, Depends(self.command_of)], request: Request, response: Response
        ) -> Response | TableAnswer:
            actor = actor_of(request)
            answer = await command_answer(
                lambda attendance: tables.run(self.kind, actor, command, attendance),
                presence,
                reactions,
                command.table_id,
                response,
            )
            if self.then is not None and isinstance(answer, TableAnswer):
                pending = self.then(presence, answer)
                if pending is not None:
                    await pending
            return answer

        router.add_api_route(
            TABLES_PATH + "/{table_id}" + self.suffix,
            endpoint,
            methods=["POST"],
            name=self.command_of.__name__,
            description=inspect.cleandoc(self.command_of.__doc__ or ""),
            response_model=TableAnswer,
            responses=COMMAND_RESPONSES,
            openapi_extra=self.mark,
        )


def command_route[C: AddressedCommand, R: BaseModel](
    suffix: str, kind: CommandKind[C], mark: dict[str, object], then: AfterAnswer | None = None
) -> Callable[[Callable[[str, R], C]], CommandRoute[C, R]]:
    """Declare the decorated mapping's route; pyright refuses a mapping whose command is not the kind's."""
    return lambda command_of: CommandRoute(suffix, kind, mark, then, command_of)


def command_router(tables: TableService, presence: Presence, reactions: ReactionLog, *routes: RouteAdder) -> APIRouter:
    router = APIRouter()
    for route in routes:
        route.add_to(router, tables, presence, reactions)
    return router
