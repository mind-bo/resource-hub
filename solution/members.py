from models import OPERATOR, Member, Refused


class Members:
    """Who can act. Knows people and nothing about items."""

    def __init__(self):
        self.by_id: dict[str, Member] = {}

    def add(self, name: str, general_area: str) -> Member:
        member = Member(f"M-{101 + len(self.by_id)}", name, general_area)
        self.by_id[member.id] = member
        return member

    def find(self, name: str) -> str:
        """The ID to act with. The operator has one too, but is not a member."""
        if name.lower() == OPERATOR:
            return OPERATOR
        for member in self.by_id.values():
            if member.name.lower() == name.lower():
                return member.id
        raise Refused(f"There is no member {name}.")

    def name(self, actor: str) -> str:
        return self.by_id[actor].name if actor in self.by_id else actor
