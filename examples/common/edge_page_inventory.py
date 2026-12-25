"""The inventory of self-contained pages driven by the example scripts.

Keeping the markup here leaves each example focused on the juia API it
demonstrates. Every page is a ``data:`` URL, so no network access is needed.
"""

TREE_PAGE_TITLE = "juia-example-tree"
MOUSE_PAGE_TITLE = "juia-example-mouse"
KEYBOARD_PAGE_TITLE = "juia-example-keyboard"
EXPECT_PAGE_TITLE = "juia-example-expect"
SCREENSHOT_PAGE_TITLE = "juia-example-screenshot"


def data_page(body: str, *, title: str) -> str:
    """Wrap ``body`` in a self-contained ``data:`` page with a distinctive title."""
    return f"data:text/html,<title>{title}</title>{body}"


TREE_PAGE = data_page(
    "<h1>juia example page</h1><button>A button</button><input type='text' value='some text'>",
    title=TREE_PAGE_TITLE,
)

MOUSE_PAGE = data_page(
    "<button id='btn'>Click me</button>"
    "<button id='hov'>Hover me</button>"
    "<h2 id='hover-state'>unhovered</h2>"
    "<input id='s' type='range' min='0' max='100' value='10' aria-label='demo-slider'>"
    "<h2 id='scroll-state'>no scroll</h2>"
    "<div style='height:3000px'></div>"
    "<script>"
    "var n=0;"
    "document.getElementById('btn').addEventListener('click',function(){"
    "  n++;this.textContent='Clicked '+n;});"
    "document.getElementById('hov').addEventListener('mouseenter',function(){"
    "  document.getElementById('hover-state').textContent='hovered!';});"
    "document.getElementById('hov').addEventListener('mouseleave',function(){"
    "  document.getElementById('hover-state').textContent='unhovered';});"
    "window.addEventListener('scroll',function(){"
    "  if(window.scrollY>100)document.getElementById('scroll-state').textContent="
    "  'scrolled to '+Math.round(window.scrollY);});"
    "</script>",
    title=MOUSE_PAGE_TITLE,
)

KEYBOARD_PAGE = data_page(
    "<input id='field' type='text' aria-label='demo-input' value='initial'>",
    title=KEYBOARD_PAGE_TITLE,
)

EXPECT_PAGE = data_page(
    "<h2 id='status'>idle</h2>"
    "<button id='btn'>Run</button>"
    "<script>"
    "document.getElementById('btn').addEventListener('click', function () {"
    "  var status = document.getElementById('status');"
    "  status.textContent = 'Working';"
    "  setTimeout(function () { status.textContent = 'Done'; }, 300);"
    "});"
    "</script>",
    title=EXPECT_PAGE_TITLE,
)

SCREENSHOT_PAGE = data_page(
    "<h1>juia screenshot example</h1>"
    "<p>This page is captured as a screenshot.</p>"
    "<button>A button</button>",
    title=SCREENSHOT_PAGE_TITLE,
)

POM_PAGE_TITLE = "juia-app-pom-example"
POM_PAGE = data_page(
    "<h1>Static POM over a restarted application</h1>"
    "<h2 id='status'>not clicked</h2>"
    "<button id='btn'>Click me</button>"
    "<input id='field' type='text' aria-label='demo-input' value='initial'>"
    "<script>"
    "document.getElementById('btn').addEventListener('click', function () {"
    "  var n = Number(this.dataset.n || '0') + 1;"
    "  this.dataset.n = String(n);"
    "  document.getElementById('status').textContent = 'clicked ' + n;"
    "});"
    "</script>",
    title=POM_PAGE_TITLE,
)
