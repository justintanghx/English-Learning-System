#!/usr/bin/env python3
"""Rebuilt independent acceptance support; all state changes use public CLI/archive paths.

This is newly reconstructed acceptance code. It is not asserted to be byte-identical
to the lost prior scratch harness. Inputs contain synthetic data only.
"""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys


def read(path):
    return json.loads(Path(path).read_text())


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    return path


def raw_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical_hash(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(data.encode()).hexdigest()


def active(state, kind):
    key, rows = ('active_goal_id', 'goal_versions') if kind == 'goal' else ('active_curriculum_id', 'curriculum_plans')
    return next(row for row in state[rows] if row['id'] == state[key])


class Harness:
    def __init__(self, repository, root, suite='rebuilt_final_assessment_applicability_acceptance'):
        self.repository = Path(repository)
        self.scripts = self.repository / 'skills/learn-english-systematically/scripts'
        self.root = Path(root)
        self.suite = suite
        self.root.mkdir(parents=True, exist_ok=False)
        self.commands, self.checks, self.findings = [], [], []
        self.source_start = self.source_hashes()

    def source_hashes(self):
        return {p.name: raw_hash(p) for p in sorted(self.scripts.glob('*.py'))}

    def check(self, label, actual, expected):
        okay = actual == expected
        row = {'label': label, 'passed': okay, 'actual': actual, 'expected': expected}
        self.checks.append(row)
        if not okay:
            self.findings.append(row)
        return okay

    def cli(self, script, *arguments, must_succeed=True):
        command = [sys.executable, '-B', str(self.scripts / script), *map(str, arguments)]
        process = subprocess.run(command, text=True, capture_output=True, timeout=60)
        self.commands.append({'argv': command, 'returncode': process.returncode,
                              'stdout': process.stdout, 'stderr': process.stderr})
        if must_succeed and process.returncode:
            raise RuntimeError(f'Public CLI failed: {script} {arguments}\n' + process.stdout + process.stderr)
        return process

    def archive(self, source, delta, label):
        before = read(source)
        folder = self.root / label
        events = folder / 'events'
        save(events / 'event.json', read(delta))
        manifest = save(folder / 'manifest.json', {
            'schema_version': before['schema_version'], 'protocol_version': before['protocol_version'],
            'revision': before['revision'], 'learner_id': before['learner_id'],
            'current_checkpoint': {'file_id': 'synthetic-local-checkpoint', 'file_sha256': raw_hash(source)},
            'last_event_id': before['event_ids'][-1] if before['event_ids'] else None})
        output = folder / 'checkpoint.json'
        original_bytes = Path(source).read_bytes()
        self.cli('learning_archive.py', 'restore', '--manifest', manifest, '--checkpoint', source,
            '--events', events, '--expected-learner', before['learner_id'], '--out', output)
        after = read(output)
        self.check(label + ': checkpoint source bytes retained', Path(source).read_bytes(), original_bytes)
        self.check(label + ': one checkpoint revision added', after['revision'], before['revision'] + 1)
        self.check(label + ': local restoration stays pending_sync', after['sync']['status'], 'pending_sync')
        # A second real restore reads the saved checkpoint and replays the same event.
        manifest2 = save(folder / 'readback-manifest.json', {
            'schema_version': after['schema_version'], 'protocol_version': after['protocol_version'],
            'revision': after['revision'], 'learner_id': after['learner_id'],
            'current_checkpoint': {'file_id': 'synthetic-local-readback', 'file_sha256': raw_hash(output)},
            'last_event_id': after['event_ids'][-1]})
        replay = folder / 'replayed-checkpoint.json'
        self.cli('learning_archive.py', 'restore', '--manifest', manifest2, '--checkpoint', output,
            '--events', events, '--expected-learner', after['learner_id'], '--out', replay)
        self.check(label + ': replay is idempotent', read(replay), after)
        self.cli('learning_engine.py', 'validate', output)
        return output

    def append(self, source, label, occurred_at, appends, changes=None):
        s = read(source)
        delta = save(self.root / label / 'fact-event.json', {
            'event_id': 'synthetic-event-' + label, 'learner_id': s['learner_id'],
            'protocol_version': s['protocol_version'], 'kind': 'checkpoint_delta', 'occurred_at': occurred_at,
            'base_revision': s['revision'], 'base_checkpoint_sha256': raw_hash(source),
            'append': copy.deepcopy(appends), 'set_fields': copy.deepcopy(changes or {})})
        return self.archive(source, delta, label + '-saved')

    def propose(self, source, spec, label, *, reject=False, reason_fragment=None):
        spec_path = save(self.root / label / 'proposal-spec.json', spec)
        event = self.root / label / 'proposal-event.json'
        run = self.cli('goal_management.py', 'propose', '--state', source, '--spec', spec_path,
                       '--base-sha256', raw_hash(source), '--out', event, must_succeed=not reject)
        if reject:
            self.check(label + ': proposal rejected', run.returncode != 0, True)
            self.check(label + ': no rejected proposal event written', event.exists(), False)
            if reason_fragment:
                self.check(label + ': rejection reason', reason_fragment in run.stdout + run.stderr, True)
            return run
        return self.archive(source, event, label + '-saved')

    def accept(self, source, label, at, *, reject=False, reason_fragment=None):
        proposal = read(source)['goal_proposals'][-1]
        spec = {'id': 'revision-' + label, 'occurred_at': at, 'accepted_at': at,
            'proposal_id': proposal['id'], 'proposal_sha256': proposal['definition_sha256'],
            'basis_sha256': proposal['basis_sha256'], 'authorization_kind': 'learner_request',
            'acceptance_ref': 'synthetic-direct-request-' + label}
        spec_path = save(self.root / label / 'acceptance-spec.json', spec)
        event = self.root / label / 'acceptance-event.json'
        run = self.cli('goal_management.py', 'accept', '--state', source, '--spec', spec_path,
                       '--base-sha256', raw_hash(source), '--out', event, must_succeed=not reject)
        if reject:
            self.check(label + ': acceptance rejected', run.returncode != 0, True)
            self.check(label + ': no rejected acceptance event written', event.exists(), False)
            if reason_fragment:
                self.check(label + ': rejection reason', reason_fragment in run.stdout + run.stderr, True)
            return run
        return self.archive(source, event, label + '-saved')

    def inspect(self, source, label):
        m = json.loads(self.cli('learning_engine.py', 'metrics', source).stdout)
        c = json.loads(self.cli('curriculum_runtime.py', 'metrics', source).stdout)
        g = json.loads(self.cli('goal_management.py', 'metrics', '--state', source).stdout)
        report = self.root / (label + '-report.html')
        self.cli('learning_engine.py', 'render', source, '--out', report)
        save(self.root / (label + '-metrics.json'), {'learning': m, 'curriculum': c, 'goal_management': g})
        self.check(label + ': metrics share identical curriculum data', m['curriculum'], c)
        self.check(label + ': report identifies current goal', read(source)['active_goal_id'] + ' · 当前目标' in report.read_text(), True)
        return m, c, g, report

    def preserve(self, source, initial, label):
        state = read(source)
        for field in ('observations', 'assessments', 'sessions', 'lesson_events', 'baseline_at', 'private_extension'):
            self.check(label + ': original ' + field + ' retained', state[field], initial[field])
        self.check(label + ': original goal immutable', state['goal_versions'][0], initial['goal_versions'][0])
        self.check(label + ': original curriculum immutable', state['curriculum_plans'][0], initial['curriculum_plans'][0])

    def finish(self):
        final = self.source_hashes()
        self.check('All functionality source bytes stable during execution', final, self.source_start)
        # Raw byte equality checks are recorded as digest strings in the published local log.
        def enc(value):
            if isinstance(value, bytes):
                return {'raw_byte_sha256': hashlib.sha256(value).hexdigest(), 'byte_length': len(value)}
            if isinstance(value, dict):
                return {k: enc(v) for k, v in value.items()}
            if isinstance(value, list):
                return [enc(v) for v in value]
            if isinstance(value, set):
                return sorted(enc(v) for v in value)
            return value
        save(self.root / 'checks.json', enc(self.checks))
        save(self.root / 'findings.json', enc(self.findings))
        save(self.root / 'command-log.json', self.commands)
        save(self.root / 'source-hashes.json', {'start': self.source_start, 'finish': final})
        result = {'suite': self.suite,
            'harness_provenance': 'Newly reconstructed; not a byte-identical replay of the lost prior scratch harness.',
            'run_directory': str(self.root), 'synthetic_data_only': True, 'cloud_operations_performed': False,
            'public_cli_invocations': len(self.commands), 'assertions_total': len(self.checks),
            'assertions_passed': sum(c['passed'] for c in self.checks), 'failures': len(self.findings),
            'source_snapshot_stable': final == self.source_start,
            'status': 'passed' if not self.findings else 'failed'}
        save(self.root / 'summary.json', result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return not self.findings
