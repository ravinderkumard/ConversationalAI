# UC6: Recommend and approve a release

Run at 2026-12-11T09:55:23, Python 3.12.14, Windows AMD64.
Encoder: not used.
All data is synthetic.

**Turn 1, veterinarian:** I clear MAM-0003.

```text
Succeeded: veterinary clearance recorded for MAM-0003. All five checks now pass.
```
Action statuses: succeeded:clearance_recorded

```text
NLU      intent=grant_clearance source=rule entities={'animal_id': 'MAM-0003'}
Dialogue kind=result code=action_result
Domain   succeeded clearance_recorded {'animal_id': 'MAM-0003', 'open_checks': []}
```

**Turn 2, coordinator:** Recommend MAM-0003 for release.

```text
Pending approval: release recommendation for MAM-0003 sent for veterinarian review.
```
Action statuses: pending_approval:recommendation_created

```text
NLU      intent=request_release source=rule entities={'animal_id': 'MAM-0003'}
Dialogue kind=result code=action_result
Domain   pending_approval recommendation_created {'animal_id': 'MAM-0003'}
```

**Turn 3, veterinarian:** Approve it.

```text
Succeeded: approval recorded for MAM-0003.
Simulated: no physical release was carried out.
```
Action statuses: succeeded:approval_recorded, simulated:release_simulated

```text
NLU      intent=approve_release source=rule entities={'refers_to_current': True}
Dialogue kind=result code=action_result
Domain   succeeded approval_recorded {'animal_id': 'MAM-0003'}
Domain   simulated release_simulated {'animal_id': 'MAM-0003'}
```
