import json
from copy import deepcopy

import pytest

from aek import codex_session_0114 as session
from aek.core import Error
from aek.workspace import digest

E = session.Expectation(digest("launch"),digest("channel"),5,7,"/fixture/read-only","label-provider","label-model")


def messages():
    thread={"id":"synthetic-server-id","cliVersion":"0.114.0","ephemeral":True,"path":None,
            "cwd":E.cwd,"modelProvider":E.provider_label,"turns":[],"preview":"",
            "source":"unknown","createdAt":1,"updatedAt":1,"status":{"type":"idle"}}
    return [{"id":5,"method":"initialize","params":{"clientInfo":{"name":"aek_fixed_probe","version":"0.1.0"}}},
            {"id":5,"result":{"userAgent":"probe/0.114.0 (Linux)"}},
            {"method":"initialized"},
            {"id":7,"method":"thread/start","params":{"cwd":E.cwd,"ephemeral":True,
               "approvalPolicy":"never","sandbox":"read-only","model":E.model_label,"modelProvider":E.provider_label}},
            {"id":7,"result":{"thread":deepcopy(thread),"model":E.model_label,"modelProvider":E.provider_label,
                "cwd":E.cwd,"approvalPolicy":"never","sandbox":{"type":"readOnly","networkAccess":False,
                "access":{"type":"restricted","includePlatformDefaults":False,"readableRoots":[E.cwd]}}}},
            {"method":"thread/started","params":{"thread":thread}}]


def encode(rows):
    return [(d,(json.dumps(m)+"\n").encode()) for d,m in zip(("tx","rx","tx","tx","rx","rx"),rows,strict=True)]


def test_session_id_is_server_correlated_not_input_or_plain_id():
    a=messages()
    result=session.correlate(encode(a),E)
    assert result["native_execution"] is False and result["included_route"]=="not-proved"
    assert result["turn_or_artifact"] is False and "synthetic-server-id" not in json.dumps(result)
    assert session.correlate(encode(a[:4]+a[4:][::-1]),E)==result
    for t in (a[4]["result"]["thread"],a[5]["params"]["thread"]):
        t["id"]="different-server-observed-id"
    assert session.correlate(encode(a),E)["session_sha256"]!=result["session_sha256"]


@pytest.mark.parametrize(("index","path","value"),[
    (0,("params","clientInfo","title"),{"spoof":"fixture"}),(1,("id",),True),(1,("result","userAgent"),"probe/0.114.01"),
    (3,("params","ephemeral"),1),(3,("params","sandbox"),"danger-full-access"),
    (4,("result","approvalPolicy"),"on-request"),
    (4,("result","modelProvider"),"fallback"),
    (4,("result","serviceTier"),"priority"),(4,("result","reasoningEffort"),"unreviewed"),
    (4,("result","thread","source"),{"surprise":"fixture"}),
    (4,("result","thread","gitInfo"),{"untrusted":"metadata"}),
    (5,("params","thread","updatedAt"),2),
    (4,("result","sandbox","networkAccess"),0),
    (4,("result","sandbox","access","includePlatformDefaults"),0),
    (4,("result","sandbox","access","readableRoots"),["/"]),
    (4,("result","thread","path"),"/persistent-session"),
    (4,("result","thread","updatedAt"),0),
    (4,("result","thread","turns"),[{"id":"not-allowed"}]),
    (5,("params","thread","id"),"foreign-thread"),
    (5,("method",),"turn/started"),
])
def test_policy_and_identity_drift_fails_closed(index,path,value):
    rows=messages()
    dst=rows[index]
    for p in path[:-1]:
        dst=dst[p]
    dst[path[-1]]=value
    with pytest.raises(Error):
        session.correlate(encode(rows),E)


def test_wrong_direction_duplicate_json_or_extra_frame_rejected():
    valid=encode(messages())
    invalid=(valid+[("tx",b'{"method":"turn/start"}\n')],
             [("rx",valid[0][1]),*valid[1:]],
             valid[:1]+[("rx",b'{"id":5,"id":6,"result":{"userAgent":"probe/0.114.0"}}\n')]+valid[2:])
    for trace in invalid:
        with pytest.raises(Error):
            session.correlate(trace,E)



def test_missing_explicit_ephemeral_null_path_is_unproved():
    rows=messages()
    del rows[4]["result"]["thread"]["path"]
    with pytest.raises(Error):
        session.correlate(encode(rows),E)
