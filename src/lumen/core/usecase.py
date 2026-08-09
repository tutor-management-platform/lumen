from collections.abc import Awaitable, Callable

type UseCase[**P, R] = Callable[P, Awaitable[R]]
