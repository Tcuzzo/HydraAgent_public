# Vendored downstream of backs-aios-skills

This directory vendors the public upstream pack so Hydra's skill spine can
discover the skills offline. It is a selective downstream, not a byte-for-byte
copy: documented standalone adaptations and Hydra-only public files are kept.

- Upstream: https://github.com/Tcuzzo/backs-aios-skills
- Pinned commit: 712a2539991821b201b2f662975ffeeca42bff6f
- Pinned repository tree: 36c11134018412edfe9354f64c57faf882d2800a
- Pinned `skills/` tree: af862506d35030d94216ecd7af047a9af9ac727c
- Local-only addition: `hive-clone-boot/` (Hydra's public hive profiles; not in upstream).

To refresh: compare the previous pin, the new upstream `skills/` tree and this
directory. Apply upstream changes while retaining the local-only files and the
standalone adaptations below, then update all three pins above. Do not flatten
the downstream with a whole-tree copy.

Local public adaptations (preserve when refreshing and carry upstream where appropriate):

- `hive-clone-boot/` contains generic public profiles.
- `cam-iot-inventory`, `backs-pack-sync`, `fleet-ladder`, `fleet-dispatch`,
  `wayfinder`, `turn-and-burn`, `optimus`, `architecture-engineer`, and the
  observation skills (`co-health`, `conscientious-objector`, `osha-bot`) retain portable methodology while removing private
  serving-code, API, deployment and promotion bindings. Public Hydra uses only
  its configured local or direct-cloud transports.
- The 0.9.10 `turn-and-burn` evidence doctrine is retained, but its upstream
  play links resolve to Hydra's packaged skill bodies because this offline
  vendor does not include the upstream `plays/` tree.
- `hydra/test_public_scrub_guard.py` guards against reintroducing private literals.

These adaptations do not change upstream ownership or license terms. A refresh
must retain the standalone boundary rather than restore private instructions.
