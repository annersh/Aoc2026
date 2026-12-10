from rich.console import Console
from rich.theme import Theme
from rich.panel import Panel
from rich.table import Table

THEME = Theme({
    "info": "cyan",
    "warning": "bold yellow",
    "error": "bold red",
    "name": "bold green",
})
class StyledTerminal:
    def write(self,text: str):
        self.console.print(text,style="info",markup=False)


class Microwave(StyledTerminal):
    buttons = ["A","[*A]","[/A]","[A->B]","[oct]","[bksp]"]
    console = Console(theme=THEME)

    def __init__(self):
        self.start()
        self.console = Console(theme=THEME)

    def start(self):
        self.write("Welcome")

    def push(self, button: str):
        match button:
            case "A":
                self.console.print("Pushed 'A")
            case "[*A]":
                self.console.print("Pushed '[*A]")

if __name__ == "__main__":
    Microwave()