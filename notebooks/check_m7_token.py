"""Exercise transient OAuth errors without a network call or real credentials."""
from pathlib import Path
import sys
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from api_client import TokenManager, requests


def check(errors, waits, success):
    ok = Mock(status_code=200)
    ok.json.return_value = dict(access_token='fixture')
    with patch.dict('os.environ', BW_CLIENT_ID='fixture', BW_CLIENT_SECRET='fixture'), \
         patch('api_client.requests.post', side_effect=errors+[ok]) as post, \
         patch('api_client.time.sleep') as sleep:
        try:
            assert TokenManager().get() == 'fixture' and success
        except SystemExit as exc:
            assert not success and exc.code == 1
        assert post.call_count == len(waits)+1
        assert [call.args[0] for call in sleep.call_args_list] == waits


if __name__ == '__main__':
    check([requests.ConnectionError(), requests.Timeout(), Mock(status_code=500, headers={}),
           Mock(status_code=429, headers={'Retry-After': '46'})], [5, 10, 20, 46], True)
    check([requests.ConnectionError()] * 5, [5, 10, 20, 40], False)
    check([Mock(status_code=400)], [], False)
    print('PASS transient recovery, retry limit and immediate credential failure')
