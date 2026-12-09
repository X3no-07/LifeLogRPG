import base64
import gzip
import hashlib
import json

from fastapi.testclient import TestClient
from baker.download_regions import bbox_at
from web.server import app, collect_files

XML = b'''<osm version="0.6"><node id="1" lat="34.26" lon="108.94"/>
<node id="2" lat="34.2601" lon="108.9401"><tag k="name" v="Example"/><tag k="tourism" v="attraction"/></node>
<way id="3"><nd ref="1"/><nd ref="2"/><tag k="highway" v="footway"/></way></osm>'''


def pack():
    bounds = bbox_at(108.94, 34.26, .8)
    ident = 'pack-' + hashlib.sha256(json.dumps(bounds).encode()).hexdigest()[:14]
    entry = {'city': '公开测试区', 'id': ident, 'bbox': list(bounds)}
    return {'entries': [entry], 'files': {ident + '.osm.gz': base64.b64encode(gzip.compress(XML)).decode()}}


def client():
    return TestClient(app, base_url='https://testserver')


def post(c, payload, maps=None, origin='https://testserver'):
    return c.post('/api/run', json={'payload': payload, 'maps': maps or {'entries': [], 'files': {}}},
                  headers={'origin': origin})


def test_session_cookie_and_cross_origin_are_restricted():
    with client() as c:
        response = c.get('/api/session')
        assert response.status_code == 200
        cookie = response.headers['set-cookie']
        assert 'HttpOnly' in cookie and 'Secure' in cookie and 'SameSite=strict' in cookie
        assert response.headers['cache-control'] == 'no-store'
        assert post(c, {'action':'search'}, origin='https://attacker.example').status_code == 403
        assert c.post('/api/run', json={'payload': {'action': 'search'}}).status_code == 403


def test_browser_map_can_be_restored_and_sessions_are_isolated():
    with client() as first, client() as second:
        first.get('/api/session'); second.get('/api/session')
        action = {'action':'search', 'city':'公开测试区', 'query':'Example'}
        response = post(first, action, pack())
        assert response.status_code == 200
        assert response.json()['result']['candidates'][0]['name'] == 'Example'
        isolated = post(second, action)
        assert isolated.status_code == 200 and isolated.json()['result']['ok'] is False


def test_untrusted_cache_paths_and_bad_compressed_data_are_rejected(tmp_path):
    with client() as c:
        c.get('/api/session')
        p = pack(); p['files']['../../config.local.json'] = 'e30='
        assert post(c, {'action':'search'}, p).status_code == 400
        p = pack(); p['files'][next(iter(p['files']))] = base64.b64encode(b'not gzip').decode()
        assert post(c, {'action':'search'}, p).status_code == 400
        assert not (tmp_path / 'config.local.json').exists()


def test_worker_output_is_restricted_to_expected_files(tmp_path):
    (tmp_path / 'iso.json').write_text('{}')
    (tmp_path / 'secret.txt').write_text('private')
    (tmp_path / 'iso-front.png').symlink_to(tmp_path / 'secret.txt')
    assert set(collect_files(tmp_path, True)) == {'iso.json'}
