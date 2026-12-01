"""The 10 standard tasks for Experiments 2 and 3.

Each task is authored once with V1 selectors and run unchanged against V1,
V2 and V3. Its last step's postcondition reads the sandbox's ground truth
(`window.__sandbox`), so "success" means the shop really ended up in the
intended state, not merely that no action threw.

Tasks 1-3 are the dashboard's seed workflows; 4-10 cover cart editing,
sorting, filtering, signing in and a long checkout.
"""

from dataclasses import dataclass

from app.models.schemas import Step
from app.seeds import SEED_WORKFLOWS, _step

_Q = "new URLSearchParams(location.search)"
_CART = "window.__sandbox?.cart"
_ORDER = "window.__sandbox?.lastOrder"


@dataclass(frozen=True)
class Task:
    task_id: str
    name: str
    target_url: str
    steps: list[Step]


def _login(prefix: str = "") -> list[Step]:
    return [
        _step(f"{prefix}open_login", "click", "#login-link", "Open the sign-in page", url_contains="/login"),
        _step(f"{prefix}username", "fill", "#input-username", "Enter the username", "alice"),
        _step(f"{prefix}password", "fill", "#input-password", "Enter the password", "secret123"),
        _step(
            f"{prefix}login",
            "click",
            "#btn-login",
            "Submit the sign-in form",
            js="window.__sandbox?.user === 'alice'",
        ),
    ]


def _checkout_details() -> list[Step]:
    return [
        _step(
            "checkout",
            "click",
            "#btn-checkout",
            "Proceed to checkout from the cart",
            url_contains="/checkout",
        ),
        _step("name", "fill", "#input-name", "Enter the recipient's full name", "Grace Hopper"),
        _step("email", "fill", "#input-email", "Enter the email address", "grace@example.com"),
        _step("address", "fill", "#input-address", "Enter the shipping address", "1 Harbour Way"),
    ]


TASKS: list[Task] = [
    *(Task(f"T{i}", w.name, w.target_url, list(w.steps)) for i, w in enumerate(SEED_WORKFLOWS, start=1)),
    Task(
        "T4",
        "Increase quantity in cart",
        "/",
        [
            _step(
                "add",
                "click",
                "#btn-add-cart-p05",
                "Add the Wireless Earbuds to the cart",
                js=f"{_CART}?.p05 === 1",
            ),
            _step("open_cart", "click", "#cart-link", "Open the shopping cart", url_contains="/cart"),
            _step(
                "inc1",
                "click",
                "#qty-inc-p05",
                "Increase the quantity of the Wireless Earbuds by one",
                js=f"{_CART}?.p05 === 2",
            ),
            _step(
                "inc2",
                "click",
                "#qty-inc-p05",
                "Increase the quantity of the Wireless Earbuds by one more",
                js=f"{_CART}?.p05 === 3",
            ),
        ],
    ),
    Task(
        "T5",
        "Remove an item from cart",
        "/",
        [
            _step(
                "add_mouse",
                "click",
                "#btn-add-cart-p10",
                "Add the Wireless Mouse to the cart",
                js=f"{_CART}?.p10 === 1",
            ),
            _step(
                "add_stand",
                "click",
                "#btn-add-cart-p12",
                "Add the Laptop Stand to the cart",
                js=f"{_CART}?.p12 === 1",
            ),
            _step("open_cart", "click", "#cart-link", "Open the shopping cart", url_contains="/cart"),
            _step(
                "remove",
                "click",
                "#btn-remove-p10",
                "Remove the Wireless Mouse from the cart",
                js=f"!{_CART}?.p10 && {_CART}?.p12 === 1",
            ),
        ],
    ),
    Task(
        "T6",
        "Sort by price and buy the most expensive",
        "/",
        [
            _step(
                "sort",
                "select",
                "#sort-select",
                "Sort the products by price from high to low",
                "price-desc",
                js=f"{_Q}.get('sort') === 'price-desc'",
            ),
            _step(
                "add",
                "click",
                "#btn-add-cart-p09",
                "Add the 34-inch Ultrawide Monitor to the cart",
                js=f"{_CART}?.p09 === 1",
            ),
            _step("open_cart", "click", "#cart-link", "Open the shopping cart", url_contains="/cart"),
        ],
    ),
    Task(
        "T7",
        "Filter a category and add an item",
        "/",
        [
            _step(
                "category",
                "select",
                "#category-filter",
                "Filter the products to the Accessories category",
                "Accessories",
                js=f"{_Q}.get('category') === 'Accessories'",
            ),
            _step(
                "add",
                "click",
                "#btn-add-cart-p11",
                "Add the USB-C Hub 7-in-1 to the cart",
                js=f"{_CART}?.p11 === 1",
            ),
            _step("open_cart", "click", "#cart-link", "Open the shopping cart", url_contains="/cart"),
        ],
    ),
    Task(
        "T8",
        "Sign in and add to cart",
        "/",
        [
            *_login(),
            _step(
                "add",
                "click",
                "#btn-add-cart-p06",
                "Add the USB Condenser Microphone to the cart",
                js=f"{_CART}?.p06 === 1",
            ),
            _step("open_cart", "click", "#cart-link", "Open the shopping cart", url_contains="/cart"),
        ],
    ),
    Task(
        "T9",
        "Search and complete a checkout",
        "/",
        [
            _step(
                "search",
                "fill",
                "#search-input",
                "Type the search term into the product search box",
                "monitor",
            ),
            _step(
                "submit",
                "click",
                "#btn-search",
                "Submit the product search",
                js=f"{_Q}.get('q') === 'monitor'",
            ),
            _step(
                "add",
                "click",
                "#btn-add-cart-p08",
                "Add the Portable USB-C Monitor to the cart",
                js=f"{_CART}?.p08 === 1",
            ),
            _step("open_cart", "click", "#cart-link", "Open the shopping cart", url_contains="/cart"),
            *_checkout_details(),
            _step(
                "place_order",
                "click",
                "#btn-place-order",
                "Place the order",
                js=(
                    f"{_ORDER}?.items?.p08 === 1 && {_ORDER}?.name === 'Grace Hopper'"
                    f" && {_ORDER}?.email === 'grace@example.com' && {_ORDER}?.address === '1 Harbour Way'"
                ),
            ),
        ],
    ),
    Task(
        "T10",
        "Decrease quantity in cart",
        "/",
        [
            _step(
                "add1",
                "click",
                "#btn-add-cart-p04",
                "Add the Noise Cancelling Headphones to the cart",
                js=f"{_CART}?.p04 === 1",
            ),
            _step(
                "add2",
                "click",
                "#btn-add-cart-p04",
                "Add the Noise Cancelling Headphones to the cart a second time",
                js=f"{_CART}?.p04 === 2",
            ),
            _step("open_cart", "click", "#cart-link", "Open the shopping cart", url_contains="/cart"),
            _step(
                "dec",
                "click",
                "#qty-dec-p04",
                "Decrease the quantity of the Noise Cancelling Headphones by one",
                js=f"{_CART}?.p04 === 1",
            ),
        ],
    ),
]

assert len(TASKS) == 10 and len({t.task_id for t in TASKS}) == 10
