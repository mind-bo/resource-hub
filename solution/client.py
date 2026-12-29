"""One terminal of the lending desk: python client.py <name>"""
import socket
import sys

ADDRESS = ("127.0.0.1", 8000)


def read_answer(stream) -> list[str]:
    """The lines of one answer. An empty line ends it. Nothing at all means the desk is gone."""
    lines = []
    while (line := stream.readline()) not in ("\n", ""):
        lines.append(line.removesuffix("\n"))
    return lines


def main() -> None:
    line = f"as {sys.argv[1]}"
    with (socket.create_connection(ADDRESS) as connection,
          connection.makefile("rw", encoding="utf-8", newline="\n") as stream):
        while True:
            stream.write(line + "\n")
            stream.flush()
            answer = read_answer(stream)
            if not answer:
                break
            *lines, prompt = answer             # the last line is what to ask next
            for text in lines:
                print(text)
            try:
                line = input(prompt)
            except EOFError:
                line = "quit"
    print("The lending desk has closed this terminal.")


if __name__ == "__main__":
    main()
