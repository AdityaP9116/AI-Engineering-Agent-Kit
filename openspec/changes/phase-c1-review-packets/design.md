## Design

Opt-in local source retrieval retains a digest and task on each eligible receipt pointer. Packet preparation checks those digests, the approved assignment contract and pinned Git blobs. Supply records the packet digest on the existing assignment. Return, assignment verification and optional parent workflow review reconcile against that digest and the same plan attempt. Persist references and digests in assignment state. The operator handles packet payloads manually.

Use the existing context estimate and assignment ceiling. Packet preparation reads a live receipt without charging, expanding or extending it. A supplied packet can be reconciled after receipt expiry because the assignment retains its approved digest.
