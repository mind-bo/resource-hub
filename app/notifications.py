from shards import Shards
from storage import item_number


class Notifications:
    """What a member has read. The notifications themselves are in the shards, each with its item, see Lists.notices."""

    def __init__(self, shards: Shards):
        self.shards = shards

    def mark_read(self, member_id: str, shown: list[tuple[str, int]]) -> None:
        """Exactly these, by item and number. "All up to this one" could mark one that nobody has seen:
        two shards commit at different moments, so one can appear below the newest."""
        numbers = {}
        for code, number in shown:
            numbers.setdefault(item_number(code), []).append(number)
        for item_id in sorted(numbers):
            with self.shards.writing(item_id) as db:
                db.execute("UPDATE notifications SET read = TRUE WHERE item_id = %s AND id = ANY(%s) AND member_id = %s AND NOT read",
                           (item_id, numbers[item_id], member_id))
