"""Private workspace lease using the same OS primitive as file transactions."""
import os
from .os_lease import OSLease


class WorkspaceLock(OSLease):
    def __init__(self, root):
        self.root=root
        super().__init__(os.path.join(root,'workspace.lock'))
