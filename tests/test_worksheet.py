import unittest
import os
from unittest.mock import patch
from fastapi import HTTPException
from api.courses import course_fields
from api import index
from tests import test_sso as fixtures

class WorksheetTests(unittest.TestCase):
    setUp=fixtures.CourseSsoTests.setUp
    tearDown=fixtures.CourseSsoTests.tearDown
    response=fixtures.CourseSsoTests.response
    begin=fixtures.CourseSsoTests.begin

    def test_editor_persistence_partial_edit_clear_and_validation(self):
        self.profile.update(account_type='staff',role='admin')
        self.client.headers.update({'Authorization':'Bearer verified-admin','X-Platform-Embedded':'1'})
        body={'title':'課程13','course_date':'2026/12/08','course_time':'13:30-16:30','checkin_start':'13:00','checkin_end':'17:00','worksheet_code':'sdgs-worksheet-20261208'}
        before=index.store.load()[1]['attendances']
        result=self.client.post('/api/admin/courses',json=body)
        self.assertEqual(result.status_code,200,result.text)
        cid=result.json()['course']['id']
        self.assertEqual(self.client.put(f'/api/admin/courses/{cid}',json={'title':'改名'}).json()['course']['worksheet_code'],body['worksheet_code'])
        page=self.client.get('/admin').text
        self.assertIn('id="modalWorksheetCode"',page)
        for invalid in ['../bad','https://evil.test','x\" onclick=bad','UPPER',None,'a'*64]:
            self.assertEqual(self.client.put(f'/api/admin/courses/{cid}',json={'worksheet_code':invalid}).status_code,422)
        self.assertEqual(self.client.put(f'/api/admin/courses/{cid}',json={'worksheet_code':''}).json()['course']['worksheet_code'],'')
        self.assertEqual(index.store.load()[1]['attendances'],before)

    def test_student_link_only_for_configured_course_and_not_admin_proxy(self):
        v,data=index.store.load();data['courses'][0]['worksheet_code']='sdgs-worksheet-20261208';index.store.save(v,data)
        state=self.begin();self.client.get('/auth/sso/callback',params={'state':state,'code':'once'},follow_redirects=False)
        response=self.client.get('/dashboard')
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(response.text.count('class="course-worksheet-button"'),1)
        self.assertIn('https://sdgs-worksheet-20261208.vercel.app/sso/login?academic_year_id=1',response.text)
        self.assertIn('has-worksheet',response.text)
        self.assertIn('data-checkin-button',response.text)

    def test_prd_suffix_preserves_the_course_code_and_points_to_prd(self):
        v,data=index.store.load();data['courses'][0]['worksheet_code']='sdgs-worksheet-20261208';index.store.save(v,data)
        state=self.begin();self.client.get('/auth/sso/callback',params={'state':state,'code':'once'},follow_redirects=False)
        with patch.dict(os.environ,{'WORKSHEET_DOMAIN_SUFFIX':'-prd'}):
            page=self.client.get('/dashboard')
        self.assertEqual(page.status_code,200,page.text)
        self.assertIn('https://sdgs-worksheet-20261208-prd.vercel.app/sso/login?academic_year_id=1',page.text)
        self.assertEqual(index.store.load()[1]['courses'][0]['worksheet_code'],'sdgs-worksheet-20261208')

    def test_management_course_list_only_returns_configured_courses_in_verified_year(self):
        self.profile.update(account_type='staff',role='admin')
        self.client.headers.update({'Authorization':'Bearer verified-admin','X-Platform-Embedded':'1'})
        version,data=index.store.load();data['courses'][0]['worksheet_code']='sdgs-worksheet-20261208'
        data['courses'][1]['worksheet_code']='  '
        index.store.save(version,data);before=index.store.load()
        page=self.client.get('/api/admin/worksheet-courses')
        self.assertEqual(page.status_code,200,page.text);self.assertEqual(len(page.json()),1)
        self.assertEqual(page.json()[0]['worksheet_code'],'sdgs-worksheet-20261208')
        self.assertIn('checkin_start',page.json()[0]);self.assertEqual(index.store.load(),before)
        index.store.initialize_year(2);self.profile['academic_year']={'id':2,'year':2027}
        self.assertEqual(self.client.get('/api/admin/worksheet-courses').json(),[])
        self.profile.update(account_type='student',role='student')
        self.assertEqual(self.client.get('/api/admin/worksheet-courses').status_code,403)
