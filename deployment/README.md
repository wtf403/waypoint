# Waypoint source deployment

The source workflow validates the app and authentication fixtures, builds the
login bundle with the pinned esbuild dependency, and streams a bounded archive
to the dedicated US2 deployment account. This is separate from the existing
OAuth credential delivery workflow.

The root-owned receiver is installed explicitly by an operator, never from the
uploaded archive. Its SSH key has a forced command, no forwarding and no PTY.
It accepts only the enumerated source paths and verifies their digests. It keeps
existing dependency environments and account/state directories, writes service
overrides for the new source, then checks readiness and the sync worker. Failure
restores the previous source overrides. The progress database is backed up before
activation; rollback never rewinds user progress automatically.

Production dependency changes require an explicit environment update. Native
phone builds/account configuration and ChatGPT hosted-app registration are
separate from a successful server deployment.
