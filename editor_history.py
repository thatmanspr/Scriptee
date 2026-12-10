"""Editor history controller, independent of curses and storage."""
import time
from history import BufferSplice, history_buffer, materialize, move_history_fields
from screenplay_buffer import ScreenplayBuffer


class EditorHistory:
    def max_undo_steps(self):
        return self.cfg.get("behavior", {}).get("max_undo_steps", 50)

    def snapshot(self):
        self._awaiting_new_undo_node = True

    def _prune_undo_tree(self):
        """Best-effort cap on tree size, mirroring the old flat stack's
        max_undo_steps trim -- but since destroying a branch is exactly
        what this feature exists to stop doing, pruning only ever removes
        the *unambiguous* (single-child, i.e. non-branching) tail of the
        tree hanging off the root, and never touches the node currently
        checked out. A tree with active branches can grow past the
        configured step count; that's the deliberate trade-off of keeping
        branches at all."""
        limit = self.max_undo_steps()
        while (self._undo_node_count > limit
               and len(self.undo_root["children"]) == 1
               and self.undo_current is not self.undo_root):
            child = self.undo_root["children"][0]
            child["buffer"] = materialize(child)
            child.pop("patch", None)
            child.pop("title_patch", None)
            child.pop("production_patch", None)
            child["parent"] = None
            self.undo_root = child
            self._history_base_node = None
            self._undo_node_count -= 1

    def _sync_current_undo_node(self, title_patch=None, production_patch=None):
        """Create (first call since the last snapshot()) or refresh
        (every call after that) the tree node for the edit currently in
        progress, from touch()."""
        if self._awaiting_new_undo_node:
            base = materialize(self.undo_current)
            node = {"patch": BufferSplice.between(base, self.buffer), "line_count": len(self.buffer),
                    "cy": self.cy, "cx": self.cx,
                    "parent": self.undo_current, "children": [], "ts": time.time()}
            if title_patch is not None:
                node["title_patch"] = title_patch
            if production_patch is not None:
                node["production_patch"] = production_patch
            self._history_base_node = self.undo_current
            self._history_base_buffer = base
            self.undo_current["children"].append(node)
            # Remembered so a plain redo() from here defaults back to this
            # branch -- the "feels just like linear undo/redo" behavior --
            # even though older branches (if any) are still reachable via
            # :undotree.
            self.undo_current["_last_child"] = node
            self.undo_current = node
            self._undo_node_count += 1
            self._awaiting_new_undo_node = False
            self._prune_undo_tree()
        else:
            node = self.undo_current
            # A direct touch of a checked-out node must not change its existing
            # children's meaning. Capture and rebase those branches first.
            children = [(child, materialize(child)) for child in node["children"]]
            parent = node["parent"]
            if parent is None:
                node["buffer"] = history_buffer(self.buffer)
                node.pop("patch", None)
            else:
                if getattr(self, "_history_base_node", None) is not parent:
                    self._history_base_node = parent
                    self._history_base_buffer = materialize(parent)
                node["patch"] = BufferSplice.between(self._history_base_buffer, self.buffer)
                node.pop("buffer", None)
            node["line_count"] = len(self.buffer)
            for child, previous in children:
                child["patch"] = BufferSplice.between(self.buffer, previous)
                child.pop("buffer", None)
                child["line_count"] = len(previous)
            self._history_base_node = parent
            self.undo_current["cy"] = self.cy
            self.undo_current["cx"] = self.cx

    def _load_undo_node(self, node):
        try:
            fields = move_history_fields(self.metadata, self.undo_current, node, "title_patch")
            production = self._history_production()
            next_production = move_history_fields(production, self.undo_current, node, "production_patch")
            buffer = ScreenplayBuffer.restore(materialize(node))
        except ValueError as exc:
            self.status = f"Undo step refused: {exc}."
            return False
        self.undo_current = node
        self.document.buffer = buffer
        if fields != self.metadata:
            self.metadata.clear()
            self.metadata.update(fields)
            self._page_cache = (1, 1, float("-inf"))
        self._restore_history_production(production, next_production)
        self._history_base_node = None
        self.cy, self.cx = node["cy"], node["cx"]
        self._awaiting_new_undo_node = False
        self.clamp_cursor()
        self.dirty = True
        self.buffer_rev += 1
        self._page_at_cache = None
        return True

    def undo(self):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        if self.undo_current["parent"] is None:
            self.status = "Already at oldest change."
            return
        if self._load_undo_node(self.undo_current["parent"]):
            self.status = "Undo."

    def redo(self):
        if self.readonly:
            self.status = "Read-only -- press 'e' to enable editing."
            return
        children = self.undo_current["children"]
        if not children:
            self.status = "Nothing to redo."
            return
        target = self.undo_current.get("_last_child")
        if not any(target is child for child in children):
            target = children[-1]
        if self._load_undo_node(target):
            self.status = "Redo."

    def _undo_leaves(self):
        """Every branch tip in the undo tree, in the order first reached
        by a depth-first walk from the root -- used by :undotree so an
        edit made after undo()ing (which no longer destroys the old
        "future", see above) stays genuinely reachable, not just
        theoretically un-deleted."""
        leaves = []
        stack = [self.undo_root]
        while stack:
            node = stack.pop()
            if node["children"]:
                stack.extend(reversed(node["children"]))
            else:
                leaves.append(node)
        return leaves

