"""Media portability, provenance, injection boundaries and honest draft status."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills/learn-english-systematically/scripts"
sys.path.insert(0, str(SCRIPTS))
import lesson_media as media
import learning_archive as archive
import learning_engine as engine
from test_curriculum_runtime import fictional_state


def spec():
    value = json.loads((ROOT / "skills/learn-english-systematically/assets/video-lesson.example.json").read_text(encoding="utf-8"))
    value["source"].update(kind="https", location="https://example.org/fictional.mp4")
    value["source"].pop("sha256")
    return value


def bytes_of(value):
    return (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode()


def review_fixture():
    state = fictional_state()
    value = spec()
    value['plan_definition_sha256'] = state['curriculum_plans'][0]['definition_sha256']
    value['source']['sha256'] = 'a' * 64
    draft = {'schema': 'english-media-learning-draft/1', 'kind': 'media_learning_draft',
             'id': 'media-draft-fictional', 'session_id': 'media-session-fictional', 'export_revision': 1,
             'review_status': 'pending_teacher_review', 'started_at': '2026-01-02T09:55:00Z', 'occurred_at': '2026-01-02T10:00:00Z',
             'source': {k: value['source'][k] for k in ('kind', 'location', 'sha256')},
             'responses': [{'question_id': q['id'], 'response': 'Fictional original response.'} for q in value['questions']]}
    for key in ('plan_id', 'plan_definition_sha256', 'lesson_id', 'activity_id', 'media_id'):
        draft[key] = value[key]
    draft['lesson_spec_sha256'] = media.spec_digest(value)
    draft['answer_attempts'] = copy.deepcopy(draft['responses'])
    review = {'learner_id': state['learner_id'], 'draft_sha256': hashlib.sha256(bytes_of(draft)).hexdigest(),
              'decision': 'accepted', 'reviewer': 'fictional-teacher', 'rationale': 'Original answers checked against the frozen activity.',
              'evidence_ref': 'fictional-review-ref', 'draft_evidence_ref': 'fictional-original-draft',
              'evidence_refs': ['fictional-original-response'], 'reviewed_at': '2026-01-02T10:02:00Z',
              'status': 'partial', 'cumulative_actual_minutes': 4, 'activity_completed': True, 'resume_activity_id': 'act-output',
              'material_binding': {'content_id': 'content-video', 'source_ref': 'fictional-verified-video', 'content_sha256': 'a' * 64,
                                   'verified_at': '2026-01-02T09:50:00Z', 'verification_ref': 'fictional-sha-verification',
                                   'same_spec_confirmed': True, 'reviewer': 'fictional-teacher'}}
    return state, value, draft, review


class LessonMediaTests(unittest.TestCase):
    def test_external_validates_without_claiming_byte_verification(self):
        value = spec()
        self.assertEqual(media.validate(value), [])
        result = media.render(value)
        self.assertIn('<video id="player" controls playsinline', result)
        self.assertIn('"local_bytes_sha256_verified":false', result)
        self.assertIn('"remote_source_fetched":false', result)
        self.assertIn("pending_teacher_review", result)
        self.assertIn("cloud_sync_status:'not_attempted'", result)
        self.assertIn("assessment_score:null", result)
        self.assertIn("completed_activity_ids:[]", result)

    def test_unsafe_urls_cannot_be_player_sources(self):
        for url in ("javascript:alert(1)", "data:video/mp4;base64,AAA", "http://example.org/v.mp4", "https://user:secret@example.org/v.mp4", "https://127.0.0.1/v.mp4", "https://[::1]/v.mp4", "https://localhost/v.mp4", "https://site.local/v.mp4", "https://example.org\\@localhost/v.mp4", "https://example.org:8080/v.mp4"):
            value = spec()
            value["source"]["location"] = url
            with self.subTest(url=url):
                self.assertTrue(media.validate(value))

    def test_no_script_or_html_injection_through_lesson_fields(self):
        value = spec()
        attack = '</script><img src=x onerror="alert(1)">@@DATA@@'
        value["title"] = attack
        value["questions"][0]["prompt"] = attack
        value["captions"][0]["text"] = attack
        value["source"]["rights"]["attribution"] = attack
        result = media.render(value)
        self.assertNotIn('<img src=x', result)
        self.assertIn('\\u003c/script\\u003e', result)
        self.assertEqual(result.count('<script id="lesson-data"'), 1)
        self.assertEqual(result.count('</script>'), 2)
        self.assertNotIn('innerHTML', result)

    def test_local_bytes_must_match_hash_and_container(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            raw = b'\x00\x00\x00\x18ftypmp42fictional-container-only'
            path = root / 'clip.mp4'
            path.write_bytes(raw)
            value = spec()
            value["source"].update(kind="local", location="clip.mp4", sha256=hashlib.sha256(raw).hexdigest())
            result = media.render(value, root)
            self.assertIn('data:video/mp4;base64,', result)
            self.assertIn('"local_bytes_sha256_verified":true', result)
            path.write_bytes(raw+b'changed')
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                media.render(value, root)
            path.write_bytes(b'not a video')
            value["source"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, 'MP4 container'):
                media.render(value, root)

    def test_traversal_and_link_only_local_copy_rejected(self):
        for location in ('../outside.mp4', '/tmp/outside.mp4', 'a/../../outside.mp4', '%2e%2e/outside.mp4', 'a\\outside.mp4', 'C:/outside.mp4', 'a//clip.mp4'):
            value = spec()
            value["source"].update(kind="local", location=location, sha256='a'*64)
            self.assertTrue(media.validate(value), location)
        value = spec()
        value["source"].update(kind="local", location='clip.mp4', sha256='a'*64)
        value["source"]["rights"]["basis"] = 'link_only'
        self.assertIn('link_only rights do not authorize embedding local media', media.validate(value))

    @unittest.skipIf(sys.platform == 'win32', 'symlink creation requires Windows developer privileges')
    def test_symlink_escape_rejected_even_with_matching_hash(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root/'allowed').mkdir()
            raw=b'\x00\x00\x00\x18ftypmp42outside'
            (root/'outside.mp4').write_bytes(raw)
            (root/'allowed/clip.mp4').symlink_to(root/'outside.mp4')
            value = spec()
            value["source"].update(kind="local", location='clip.mp4', sha256=hashlib.sha256(raw).hexdigest())
            with self.assertRaisesRegex(ValueError, 'escapes'):
                media.render(value, root/'allowed')

    def test_required_retrieval_and_ordering(self):
        for mutation in (lambda x:x['segments'][1].update(start=5), lambda x:x['segments'][0].update(end=61), lambda x:x['segments'][1].update(question_id='video-q1'), lambda x:x['questions'][0].update(answer_key='secret'), lambda x:x.update(purpose='assessment'), lambda x:x.update(questions=[])):
            value=spec(); mutation(value)
            self.assertTrue(media.validate(value))

    def test_ill_typed_inputs_return_errors(self):
        self.assertTrue(media.validate([]))
        for mutation in (lambda x:x.update(source=[]), lambda x:x['source'].update(kind=[]), lambda x:x['source']['rights'].update(basis=[]), lambda x:x['segments'][0].update(id=[]), lambda x:x['segments'][0].update(question_id={}), lambda x:x.update(duration_seconds=float('nan')), lambda x:x.update(duration_seconds=True)):
            value=spec(); mutation(value)
            self.assertTrue(media.validate(value))

    def test_vtt_is_timed_and_escaped(self):
        value=spec()
        value['captions'][0]['text']='<voice> Literal & safe'
        vtt=media.captions_vtt(value)
        self.assertTrue(vtt.startswith('WEBVTT\n'))
        self.assertIn('00:00:00.000 --> 00:00:18.000', vtt)
        self.assertIn('&lt;voice&gt; Literal &amp; safe', vtt)

    def test_cli_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); source=root/'lesson.json'; out=root/'player.html'
            source.write_text(json.dumps(spec()),encoding='utf-8')
            command=[sys.executable,str(SCRIPTS/'lesson_media.py'),'render','--lesson',str(source),'--out',str(out)]
            first=subprocess.run(command,capture_output=True,text=True)
            self.assertEqual(first.returncode,0,first.stderr)
            before=out.read_bytes()
            second=subprocess.run(command,capture_output=True,text=True)
            self.assertEqual(second.returncode,2)
            self.assertEqual(out.read_bytes(),before)

    def test_no_audio_remains_visual_and_not_listening_evidence(self):
        value=spec();value['source'].update(has_audio=False,narration='No audio track; visual teaching only.')
        self.assertEqual(media.validate(value),[])
        result=media.render(value)
        self.assertIn('"has_audio":false',result)
        self.assertIn('无音轨 · 仅视觉教学',result)
        self.assertIn('assessment_score:null',result)

    def test_review_creates_same_archive_delta_without_whole_lesson_completion(self):
        state,value,draft,review=review_fixture()
        raw=bytes_of(state)
        result=media.review_draft(raw,value,bytes_of(draft),review)
        event=result['event']; entry=event['append']['lesson_events'][0]
        self.assertEqual(event['kind'],'checkpoint_delta')
        self.assertEqual(event['base_checkpoint_sha256'],hashlib.sha256(raw).hexdigest())
        self.assertEqual(entry['status'],'partial')
        self.assertEqual(entry['completed_activity_ids'],['act-video'])
        self.assertEqual(entry['resume_activity_id'],'act-output')
        self.assertEqual(entry['actual_minutes'],4)
        self.assertFalse(result['cloud_write_performed'])
        before=copy.deepcopy(state)
        archive._delta_event(state,{'event':event})
        self.assertEqual(engine.validate(state),[])
        self.assertEqual(state['goal_versions'],before['goal_versions'])
        self.assertEqual(state['curriculum_plans'],before['curriculum_plans'])
        self.assertEqual(state['assessments'],before['assessments'])
        self.assertEqual(len(state['lesson_events']),1)

    def test_review_rejects_wrong_binding_or_unconfirmed_time(self):
        for mutation in (lambda s,v,d,r:r.update(learner_id='another-learner'),
                         lambda s,v,d,r:d.update(lesson_id='lesson-two'),
                         lambda s,v,d,r:v.update(plan_definition_sha256='b'*64),
                         lambda s,v,d,r:r.update(cumulative_actual_minutes=None),
                         lambda s,v,d,r:r.update(status='completed'),
                         lambda s,v,d,r:d['source'].update(sha256='b'*64)):
            state,value,draft,review=review_fixture(); mutation(state,value,draft,review)
            with self.assertRaises(ValueError):
                media.review_draft(bytes_of(state),value,bytes_of(draft),review)

    def test_replay_is_idempotent_but_nonce_conflicts_are_rejected(self):
        state,value,draft,review=review_fixture()
        first=media.review_draft(bytes_of(state),value,bytes_of(draft),review)
        archive._delta_event(state,{'event':first['event']})
        repeated=media.review_draft(bytes_of(state),value,bytes_of(draft),review)
        self.assertEqual(repeated['status'],'already_recorded')
        self.assertIsNone(repeated['event'])
        draft['responses'][0]['response']='Changed after recording'
        draft['answer_attempts'][0]['response']='Changed after recording'
        review['draft_sha256']=hashlib.sha256(bytes_of(draft)).hexdigest()
        with self.assertRaisesRegex(ValueError,'conflicting replay'):
            media.review_draft(bytes_of(state),value,bytes_of(draft),review)

    def test_review_does_not_accept_missing_tasks_or_false_material_binding(self):
        state,value,draft,review=review_fixture()
        draft['responses'].pop()
        review['draft_sha256']=hashlib.sha256(bytes_of(draft)).hexdigest()
        with self.assertRaisesRegex(ValueError,'responses remain missing'):
            media.review_draft(bytes_of(state),value,bytes_of(draft),review)
        state,value,draft,review=review_fixture()
        review['material_binding']['same_spec_confirmed']=False
        with self.assertRaisesRegex(ValueError,'frozen lesson specification'):
            media.review_draft(bytes_of(state),value,bytes_of(draft),review)

    def test_continuation_snapshots_add_only_new_minutes_and_preserve_first_attempts(self):
        state,value,draft,review=review_fixture()
        first=media.review_draft(bytes_of(state),value,bytes_of(draft),review)
        archive._delta_event(state,{'event':first['event']})
        draft.update(id='media-draft-fictional-r2', export_revision=2, previous_draft_id='media-draft-fictional', occurred_at='2026-01-02T10:04:00Z')
        draft['answer_attempts'].append({'question_id':'video-q1','response':'Second attempt after feedback.'})
        review.update(draft_sha256=hashlib.sha256(bytes_of(draft)).hexdigest(), cumulative_actual_minutes=7,
                      reviewed_at='2026-01-02T10:05:00Z')
        second=media.review_draft(bytes_of(state),value,bytes_of(draft),review)
        archive._delta_event(state,{'event':second['event']})
        self.assertEqual([e['actual_minutes'] for e in state['lesson_events']],[4,3])
        self.assertEqual(engine.validate(state),[])
        draft.update(id='media-draft-fictional-r3', export_revision=3)
        draft['responses'][0]['response']='A replacement of the original answer'
        draft['answer_attempts'][0]['response']='A replacement of the original answer'
        review['draft_sha256']=hashlib.sha256(bytes_of(draft)).hexdigest()
        with self.assertRaisesRegex(ValueError,'original first response'):
            media.review_draft(bytes_of(state),value,bytes_of(draft),review)

    def test_media_must_belong_to_activity_and_video_slot(self):
        state,value,draft,review=review_fixture()
        plan=state['curriculum_plans'][0]
        plan['lessons'][0]['media_slots'][0]['activity_id']='act-output'
        import curriculum_runtime
        plan['definition_sha256']=curriculum_runtime.plan_digest(plan)
        value['plan_definition_sha256']=plan['definition_sha256']
        draft['plan_definition_sha256']=plan['definition_sha256']
        draft['lesson_spec_sha256']=media.spec_digest(value)
        review['draft_sha256']=hashlib.sha256(bytes_of(draft)).hexdigest()
        with self.assertRaisesRegex(ValueError,'frozen video slot'):
            media.review_draft(bytes_of(state),value,bytes_of(draft),review)

    def test_review_cli_restores_through_the_existing_archive_chain(self):
        state,value,draft,review=review_fixture()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); events=root/'events';events.mkdir()
            for name,document in [('checkpoint',state),('lesson',value),('draft',draft),('review',review)]:
                (root/(name+'.json')).write_bytes(bytes_of(document))
            manifest={'learner_id':state['learner_id'],'schema_version':'1.0','protocol_version':'1.0.1',
                      'revision':state['revision'],'current_checkpoint':{'file_id':'fictional-checkpoint',
                      'file_sha256':hashlib.sha256((root/'checkpoint.json').read_bytes()).hexdigest()},'last_event_id':None}
            (root/'manifest.json').write_bytes(bytes_of(manifest))
            args=[sys.executable,str(SCRIPTS/'lesson_media.py'),'review-draft']
            for name in ('checkpoint','lesson','draft','review'):
                args.extend(['--'+name,str(root/(name+'.json'))])
            args.extend(['--out',str(events/'media-reviewed.json')])
            process=subprocess.run(args,capture_output=True,text=True)
            self.assertEqual(process.returncode,0,process.stderr)
            bundle=archive.inspect_archive(root/'manifest.json',root/'checkpoint.json',events,state['learner_id'])
            self.assertEqual(bundle['blockers'],[])
            restored,receipt=archive.restore_archive(bundle)
            self.assertEqual(engine.validate(restored),[])
            self.assertEqual(restored['revision'],state['revision']+1)
            self.assertEqual(restored['lesson_events'][0]['resume_activity_id'],'act-output')
            self.assertEqual(restored['assessments'],state['assessments'])
            self.assertFalse(receipt['cloud_write_performed'])

    def test_same_base_concurrent_snapshot_minutes_are_rejected_after_merge(self):
        state,value,draft,review=review_fixture()
        first=media.review_draft(bytes_of(state),value,bytes_of(draft),review)['event']
        draft.update(id='media-draft-fictional-r2',export_revision=2,occurred_at='2026-01-02T10:04:00Z')
        review.update(cumulative_actual_minutes=7,reviewed_at='2026-01-02T10:05:00Z',draft_sha256=hashlib.sha256(bytes_of(draft)).hexdigest())
        second=media.review_draft(bytes_of(state),value,bytes_of(draft),review)['event']
        archive._delta_event(state,{'event':first});archive._delta_event(state,{'event':second})
        self.assertTrue(any('minutes conflict after merge' in e for e in media.validate_reviews(state)))

    def test_late_review_cannot_shift_early_learning_after_a_release_window(self):
        state,value,draft,review=review_fixture()
        plan=state['curriculum_plans'][0]
        plan['lessons'][0]['not_before']='2026-01-09T09:00:00Z'
        import curriculum_runtime
        plan['definition_sha256']=curriculum_runtime.plan_digest(plan)
        value['plan_definition_sha256']=plan['definition_sha256'];draft['plan_definition_sha256']=plan['definition_sha256']
        draft['lesson_spec_sha256']=media.spec_digest(value)
        review.update(reviewed_at='2026-01-10T10:00:00Z',draft_sha256=hashlib.sha256(bytes_of(draft)).hexdigest())
        with self.assertRaisesRegex(ValueError,'before its lesson became available'):
            media.review_draft(bytes_of(state),value,bytes_of(draft),review)

    def test_review_binds_original_questions_and_captions_not_only_video_bytes(self):
        for kind in ('questions','captions'):
            state,value,draft,review=review_fixture()
            if kind=='questions':
                value['questions'][0]['prompt']='A different question with the same ID.'
            else:
                value['captions'][0]['text']='A changed supporting transcript.'
            with self.assertRaisesRegex(ValueError,'original teaching specification changed'):
                media.review_draft(bytes_of(state),value,bytes_of(draft),review)


if __name__ == '__main__':
    unittest.main()
