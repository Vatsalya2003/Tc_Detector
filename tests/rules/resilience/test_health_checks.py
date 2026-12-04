"""health-checks rule: one service-unit candidate per service with a guideline signal."""

from __future__ import annotations

from pathlib import Path

from tc_detector.contracts.candidate import Candidate
from tc_detector.rules.resilience.health_checks import RULE_ID, detect

ACTUATOR_POM = """\
<project>
  <dependencies>
    <dependency>
      <groupId>org.springframework.boot</groupId>
      <artifactId>spring-boot-starter-actuator</artifactId>
    </dependency>
  </dependencies>
</project>
"""

COMMENTED_POM = """\
<project>
  <!--
  <dependency><artifactId>spring-boot-starter-actuator</artifactId></dependency>
  -->
</project>
"""

INDICATOR = """\
package shop;

import org.springframework.boot.actuate.health.Health;
import org.springframework.boot.actuate.health.HealthIndicator;

class PaymentsHealth implements HealthIndicator {
    public Health health() { return Health.up().build(); }
}
"""

INDICATOR_BEAN = """\
package shop;

import org.springframework.boot.actuate.health.HealthIndicator;

class HealthConfig {
    @Bean
    public HealthIndicator stockHealth() { return () -> null; }
}
"""

# Same names, but not actuator's types: no candidate.
LOOKALIKE = """\
package shop;

interface HealthIndicator { boolean ok(); }
class Mine implements HealthIndicator { public boolean ok() { return true; } }
"""

DEPLOYMENT = """\
apiVersion: apps/v1
kind: Deployment
spec:
  template:
    spec:
      containers:
        - name: orders
          livenessProbe:
            httpGet: {path: /health, port: 8080}
"""

HEALTH_CONFIG = """\
spring:
  application:
    name: {name}
management:
  endpoint:
    health:
      show-details: always
"""


def _repo(tmp_path: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    return tmp_path


def _found(repo: Path) -> dict[str, Candidate]:
    return {c.service: c for c in detect(repo, "shop", "abc1234")}


def _app(name: str) -> str:
    return f"spring:\n  application:\n    name: {name}\n"


def test_actuator_dependency_makes_a_service_candidate(tmp_path):
    repo = _repo(
        tmp_path,
        {
            "orders/pom.xml": ACTUATOR_POM,
            "orders/src/main/resources/application.yml": _app("orders"),
            "billing/pom.xml": "<project/>",
            "billing/src/main/resources/application.yml": _app("billing"),
        },
    )
    found = _found(repo)
    assert set(found) == {"orders"}
    c = found["orders"]
    assert (c.unit, c.file, c.line_start, c.rule_id) == ("service", None, None, RULE_ID)
    assert "strong: pom.xml:5: <artifactId>spring-boot-starter-actuator</artifactId>" in c.snippet
    assert Candidate.from_dict(c.to_dict()) == c


def test_gradle_dependency_counts_and_a_commented_one_does_not(tmp_path):
    repo = _repo(
        tmp_path,
        {
            "orders/build.gradle": (
                "dependencies {\n"
                "  implementation 'org.springframework.boot:spring-boot-starter-actuator'\n}\n"
            ),
            "billing/pom.xml": COMMENTED_POM,
            "stock/build.gradle": "// implementation 'spring-boot-starter-actuator'\n",
        },
    )
    assert set(_found(repo)) == {"orders"}


def test_custom_health_indicators_count_only_from_actuator(tmp_path):
    repo = _repo(
        tmp_path,
        {
            "orders/pom.xml": "<project/>",
            "orders/src/main/java/shop/PaymentsHealth.java": INDICATOR,
            "stock/pom.xml": "<project/>",
            "stock/src/main/java/shop/HealthConfig.java": INDICATOR_BEAN,
            "billing/pom.xml": "<project/>",
            "billing/src/main/java/shop/Mine.java": LOOKALIKE,
            # Test code is never scanned.
            "audit/pom.xml": "<project/>",
            "audit/src/test/java/shop/PaymentsHealth.java": INDICATOR,
        },
    )
    found = _found(repo)
    assert set(found) == {"orders", "stock"}
    assert "health indicator class PaymentsHealth" in found["orders"].snippet
    assert "health indicator bean stockHealth()" in found["stock"].snippet


def test_kubernetes_probes_count_inside_the_service_folder_only(tmp_path):
    repo = _repo(
        tmp_path,
        {
            "orders/pom.xml": "<project/>",
            "orders/k8s/deployment.yaml": DEPLOYMENT,
            "billing/pom.xml": "<project/>",
            "deploy/billing.yaml": DEPLOYMENT,  # outside every service: can't be labelled
        },
    )
    found = _found(repo)
    assert set(found) == {"orders"}
    assert "strong: k8s/deployment.yaml:8: Kubernetes livenessProbe" in found["orders"].snippet


def test_health_settings_alone_are_not_enough_but_are_listed(tmp_path):
    repo = _repo(
        tmp_path,
        {
            "orders/pom.xml": ACTUATOR_POM,
            "orders/src/main/resources/application.yml": HEALTH_CONFIG.format(name="orders"),
            "billing/pom.xml": "<project/>",
            "billing/src/main/resources/application.yml": HEALTH_CONFIG.format(name="billing"),
        },
    )
    found = _found(repo)
    assert set(found) == {"orders"}
    assert "supporting: src/main/resources/application.yml:6: health:" in found["orders"].snippet


def test_cli_names_the_repo_from_targets_yaml_and_guards_the_held_out_set(tmp_path, capsys):
    from tc_detector.rules.resilience.cli import main

    folder = _repo(tmp_path / "targets/course/week6", {"orders/pom.xml": ACTUATOR_POM})
    (tmp_path / "targets.yaml").write_text(
        "targets:\n  - name: course\n    commit: abc1234\n    path: week6\n    role: test\n",
        encoding="utf-8",
    )
    common = ["--repo", str(folder), "--targets", str(tmp_path / "targets.yaml")]
    assert main(common) == 2
    assert "held-out test set" in capsys.readouterr().err
    assert main([*common, "--held-out", "--pattern", "health-checks"]) == 0
    assert capsys.readouterr().out.startswith("course:orders:-:service:health-checks")


def test_a_root_compose_health_check_is_ignored(tmp_path):
    repo = _repo(
        tmp_path,
        {
            "docker-compose.yml": "services:\n  orders:\n    healthcheck:\n      test: curl x\n",
            "orders/pom.xml": "<project/>",
        },
    )
    assert _found(repo) == {}
