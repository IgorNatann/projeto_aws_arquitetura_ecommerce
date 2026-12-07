import pytest

from rds_acesso_ip import Plan, Rule, description_for, plan_changes, to_cidr

HOME = "198.51.100.7/32"
WORK = "203.0.113.10/32"


def test_new_machine_is_authorized():
    rules = [Rule("sgr-1", HOME, "admin:casa")]
    assert plan_changes(rules, "trabalho", WORK) == Plan(authorize=WORK)


def test_same_ip_again_is_noop():
    rules = [Rule("sgr-1", WORK, "admin:trabalho")]
    assert plan_changes(rules, "trabalho", WORK) == Plan()


def test_changed_ip_replaces_old_rule():
    rules = [Rule("sgr-1", HOME, "admin:casa"), Rule("sgr-2", WORK, "admin:trabalho")]
    new_ip = "203.0.113.99/32"
    assert plan_changes(rules, "trabalho", new_ip) == Plan(authorize=new_ip, revoke=("sgr-2",))


def test_existing_cidr_with_other_description_is_renamed():
    rules = [Rule("sgr-1", HOME, "DBeaver - home")]
    assert plan_changes(rules, "casa", HOME) == Plan(rename=(("sgr-1", HOME),))


def test_revoke_removes_only_rules_of_that_name():
    rules = [Rule("sgr-1", HOME, "admin:casa"), Rule("sgr-2", None, "Lambdas")]
    assert plan_changes(rules, "casa", None) == Plan(revoke=("sgr-1",))


@pytest.mark.parametrize("ip", ["10.0.0.1", "127.0.0.1", "::1", "nao-e-ip"])
def test_to_cidr_rejects_non_public_ipv4(ip):
    with pytest.raises(ValueError):
        to_cidr(ip)


def test_to_cidr_accepts_public_ipv4():
    assert to_cidr(" 8.8.8.8\n") == "8.8.8.8/32"


@pytest.mark.parametrize("name", ["", "com espaco", "x;rm"])
def test_description_rejects_bad_names(name):
    with pytest.raises(ValueError):
        description_for(name)
