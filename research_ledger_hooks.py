"""Synthetic runner accounting adapter; no fitting or data admission here.

The caller must use a fresh ledger, a preflighted plan and genuine synthetic
inputs. Hashes are declarations, not authenticated lineage. Persistence errors
abort the run instead of being classified as model failures. A crash can leave
reserved slots spent with no terminal result. No automatic resume or retry.
"""
import json
import research_run_ledger as ledger


class AccountingError(RuntimeError):
    pass


class RunAccounting:
    def __init__(self, path, manifest, requested, models):
        # Copy the validated JSON before creating anything; ordinary callers
        # must not mutate the input concurrently during this initial capture.
        canonical, _ = ledger._manifest(manifest)
        self._manifest = json.loads(canonical)
        if (self._manifest['folds'] != [[o,i] for o,i in requested]
                or self._manifest['models'] != list(models)):
            raise ValueError('ledger does not match preflighted dispatch plan')
        self._path = path
        self._pending = set()
        ledger.create(path,self._manifest)

    def before_dispatch(self, outer, inner, model):
        key = (outer,inner,model)
        try:
            ledger.reserve(self._path,self._manifest,*key)
        except Exception as exc:
            raise AccountingError('cannot persist reservation') from exc
        self._pending.add(key)

    def after_trial(self, trial):
        """Use only internally generated trial results from the runner."""
        keys = {(trial.outer_index,trial.inner_index,a.model_id)
                for a in trial.attempts if a.attempted}
        try:
            pending = {k for k in self._pending if k[:2] == (trial.outer_index,trial.inner_index)}
            if keys != pending:
                raise ValueError('attempt/reservation mismatch')
            scores = {s.model_id:s for s in trial.scores}
            predictions = ({p.model.model_id:p for p in trial.predictions.predictions}
                           if trial.predictions is not None else {})
            for key in sorted(keys):
                model = key[2]
                if trial.status == 'failed':
                    ledger.finish(self._path,self._manifest,*key,failure=trial.failure_stage)
                else:
                    if trial.status != 'completed' or not trial.outcomes_complete:
                        raise ValueError('incomplete trial')
                    s, p = scores[model], predictions[model]
                    if s.status != p.status:
                        raise ValueError('score/prediction status mismatch')
                    if p.status != 'ok':
                        ledger.finish(self._path,self._manifest,*key,failure=p.status)
                    else:
                        ledger.finish(self._path,self._manifest,*key,result=dict(
                            scheduled=s.scheduled,supplied=s.supplied,ready=s.ready_labels,
                            predictions=s.predictions,scored=s.scored,brier=s.brier,log_loss=s.log_loss,
                            paired_frequency_brier=s.paired_frequency_brier,
                            paired_frequency_log_loss=s.paired_frequency_log_loss,
                            prediction_sha256=p.digest,outcome_sha256=trial.outcome_hash))
                self._pending.remove(key)
        except Exception as exc:
            raise AccountingError('cannot persist trial result') from exc

    def summary(self):
        if self._pending:
            raise AccountingError('unreconciled reservations')
        return ledger.inspect(self._path,self._manifest)
