"""Three classic workflows against the sandbox, authored with V1 selectors.

Postconditions read `window.__sandbox` (the sandbox's ground-truth state),
so they hold on every site version and catch a heal that clicked the wrong
thing.
"""

from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import Workflow
from app.models.schemas import Step, WorkflowCreate

_Q = "new URLSearchParams(location.search)"
_ORDER = "window.__sandbox?.lastOrder"


def _step(
    step_id: str, action: str, selector: str, intent: str, value: str | None = None, **expect: str
) -> Step:
    return Step.model_validate(
        {
            "step_id": step_id,
            "action": action,
            "selector": selector,
            "semantic_intent": intent,
            "value": value,
            "expect": expect or None,
        }
    )


SEED_WORKFLOWS: list[WorkflowCreate] = [
    WorkflowCreate(
        name="Search and add to cart",
        description="Search for keyboards, add a specific one to the cart, open the cart.",
        target_url="/",
        steps=[
            _step(
                "search",
                "fill",
                "#search-input",
                "Type the search term into the product search box",
                "keyboard",
            ),
            _step(
                "submit",
                "click",
                "#btn-search",
                "Submit the product search",
                js=f"{_Q}.get('q') === 'keyboard'",
            ),
            _step(
                "add",
                "click",
                "#btn-add-cart-p03",
                "Add the Ergonomic Split Keyboard to the cart",
                js="(window.__sandbox?.cart?.p03 ?? 0) >= 1",
            ),
            _step("open_cart", "click", "#cart-link", "Open the shopping cart", url_contains="/cart"),
        ],
    ),
    WorkflowCreate(
        name="Checkout",
        description="Add a product, go through the cart and place an order with shipping details.",
        target_url="/",
        steps=[
            _step(
                "add",
                "click",
                "#btn-add-cart-p01",
                "Add the Wireless Mechanical Keyboard to the cart",
                js="(window.__sandbox?.cart?.p01 ?? 0) >= 1",
            ),
            _step("open_cart", "click", "#cart-link", "Open the shopping cart", url_contains="/cart"),
            _step(
                "checkout",
                "click",
                "#btn-checkout",
                "Proceed to checkout from the cart",
                url_contains="/checkout",
            ),
            _step("name", "fill", "#input-name", "Enter the recipient's full name", "Ada Lovelace"),
            _step("email", "fill", "#input-email", "Enter the email address", "ada@example.com"),
            _step(
                "address", "fill", "#input-address", "Enter the shipping address", "12 Analytical Engine St"
            ),
            _step(
                "place_order",
                "click",
                "#btn-place-order",
                "Place the order",
                # Also proves each value went into the right field (V3 reorders them).
                js=(
                    f"{_ORDER}?.name === 'Ada Lovelace' && {_ORDER}?.email === 'ada@example.com'"
                    f" && {_ORDER}?.address === '12 Analytical Engine St'"
                ),
            ),
        ],
    ),
    WorkflowCreate(
        name="Sign in and filter",
        description="Sign in, then filter the catalogue by category and sort by price.",
        target_url="/",
        steps=[
            _step("open_login", "click", "#login-link", "Open the sign-in page", url_contains="/login"),
            _step("username", "fill", "#input-username", "Enter the username", "alice"),
            _step("password", "fill", "#input-password", "Enter the password", "secret123"),
            _step(
                "login",
                "click",
                "#btn-login",
                "Submit the sign-in form",
                js="window.__sandbox?.user === 'alice'",
            ),
            _step(
                "category",
                "select",
                "#category-filter",
                "Filter the products to the Audio category",
                "Audio",
                js=f"{_Q}.get('category') === 'Audio'",
            ),
            _step(
                "sort",
                "select",
                "#sort-select",
                "Sort the products by price from low to high",
                "price-asc",
                js=f"{_Q}.get('sort') === 'price-asc'",
            ),
        ],
    ),
]


def workflow_row(data: WorkflowCreate) -> Workflow:
    steps: list[dict[str, Any]] = [s.model_dump(mode="json") for s in data.steps]
    return Workflow(
        name=data.name,
        description=data.description,
        target_url=data.target_url,
        steps_json=steps,
        baseline_steps_json=[dict(s) for s in steps],
    )


async def seed_if_empty(db: AsyncSession) -> None:
    if await db.scalar(select(func.count()).select_from(Workflow)):
        return
    db.add_all(workflow_row(w) for w in SEED_WORKFLOWS)
    await db.commit()
