"""Tests for the custom-metrics rule (GUIDELINES.md, `custom-metrics`).

Every Java source below starts at line 1, so the expected line numbers can be counted.
"""

from tc_detector.contracts.candidate import Category, Unit
from tc_detector.llm.context import numbered_snippet
from tc_detector.rules.observability.custom_metrics import RULE_ID, detect
from tc_detector.scanner import scan
from tests.rules.observability.fake_repos import COMMIT, JAVA, check, dep, pom, shop, write

ORDERS = f"shop-orders/{JAVA}"

RESOURCE = """package com.shop;

import io.micrometer.core.annotation.Timed;

@Timed("shop.orders")
@RestController
class OrderResource {
}
"""

BUILDER = (
    "import io.micrometer.core.instrument.Counter;\n"  # 1
    "import io.micrometer.core.instrument.MeterRegistry;\n"  # 2
    "\n"  # 3
    "class Orders {\n"  # 4
    "  private final Counter placed;\n"  # 5
    "  Orders(MeterRegistry registry) {\n"  # 6
    '    this.placed = Counter.builder("orders.placed")\n'  # 7
    '        .description("Orders placed")\n'  # 8
    '        .tag("channel", "web")\n'  # 9
    "        .register(registry);\n"  # 10
    "  }\n"  # 11
    "}\n"  # 12
)

# customers-service's MetricConfig.java in PetClinic, word for word (GUIDELINES edge cases).
PETCLINIC_METRIC_CONFIG = """package org.springframework.samples.petclinic.customers.config;

import io.micrometer.core.aop.TimedAspect;
import io.micrometer.core.instrument.MeterRegistry;
import org.jspecify.annotations.NonNull;
import org.springframework.boot.micrometer.metrics.autoconfigure.MeterRegistryCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class MetricConfig {

  @Bean
  MeterRegistryCustomizer<@NonNull MeterRegistry> metricsCommonTags() {
      return registry -> registry.config().commonTags("application", "petclinic");
  }

  @Bean
  TimedAspect timedAspect(MeterRegistry registry) {
    return new TimedAspect(registry);
  }

}
"""


def run(root):
    return check(detect(root, "shop", COMMIT))


def found(root):
    """(file name, line_start, line_end) of every candidate."""
    return [(c.file.rsplit("/", 1)[-1], c.line_start, c.line_end) for c in run(root)]


# ------------------------------------------------------------------ annotations


def test_class_level_timed_is_a_one_line_candidate(tmp_path):
    shop(tmp_path)
    write(tmp_path, f"{ORDERS}/OrderResource.java", RESOURCE)
    [c] = run(tmp_path)
    assert (c.service, c.file, c.unit, c.line_start, c.line_end) == (
        "orders-service",
        f"{JAVA}/OrderResource.java",
        Unit.LINE_RANGE,
        5,
        5,
    )
    assert (c.pattern, c.category, c.rule_id) == (
        "custom-metrics",
        Category.OBSERVABILITY,
        RULE_ID,
    )
    assert c.snippet == '@Timed("shop.orders")'


def test_method_level_and_fully_qualified_annotations_count(tmp_path):
    shop(tmp_path)
    java = (
        "class Orders {\n"  # 1
        '  @Counted(value = "orders.placed")\n'  # 2
        "  void place() {}\n"  # 3
        "  @io.micrometer.core.annotation.Timed\n"  # 4
        "  void ship() {}\n"  # 5
        "}\n"
    )
    write(tmp_path, f"{ORDERS}/Orders.java", java)
    assert found(tmp_path) == [("Orders.java", 2, 2), ("Orders.java", 4, 4)]


def test_annotations_count_whatever_library_they_come_from(tmp_path):
    shop(tmp_path)
    java = (
        "import com.codahale.metrics.annotation.Timed;\n\nclass A {\n  @Timed\n  void a() {}\n}\n"
    )
    write(tmp_path, f"{ORDERS}/A.java", java)
    assert found(tmp_path) == [("A.java", 4, 4)]


def test_wrapped_annotation_spans_to_its_closing_paren(tmp_path):
    shop(tmp_path)
    java = (
        "class Orders {\n"  # 1
        '  @Timed(value = "orders.latency",\n'  # 2
        '         extraTags = {"region", "eu"},\n'  # 3
        "         histogram = true)\n"  # 4
        "  void place() {}\n"  # 5
        "}\n"
    )
    write(tmp_path, f"{ORDERS}/Orders.java", java)
    [c] = run(tmp_path)
    assert (c.line_start, c.line_end) == (2, 4)
    assert c.snippet == "\n".join(java.split("\n")[1:4])


# ------------------------------------------------------------------ meter calls


def test_registry_calls_count_with_the_whole_statement_as_range(tmp_path):
    shop(tmp_path)
    java = (
        "import io.micrometer.core.instrument.MeterRegistry;\n"  # 1
        "\n"  # 2
        "class Orders {\n"  # 3
        "  private final MeterRegistry registry;\n"  # 4
        "  void place() {\n"  # 5
        '    registry.counter("orders.placed", "type", "web").increment();\n'  # 6
        '    this.registry.timer("orders.latency")\n'  # 7
        "        .record(() -> work());\n"  # 8
        '    registry.gauge("orders.open", openOrders);\n'  # 9
        "  }\n"  # 10
        "}\n"
    )
    write(tmp_path, f"{ORDERS}/Orders.java", java)
    assert found(tmp_path) == [("Orders.java", 6, 6), ("Orders.java", 7, 8), ("Orders.java", 9, 9)]


def test_builder_chain_is_one_range_from_first_line_to_semicolon(tmp_path):
    shop(tmp_path)
    write(tmp_path, f"{ORDERS}/Orders.java", BUILDER)
    [c] = run(tmp_path)
    assert (c.line_start, c.line_end) == (7, 10)
    assert c.snippet == "\n".join(BUILDER.split("\n")[6:10])


def test_gauge_builder_with_a_lambda_block_inside_a_meter_binder(tmp_path):
    shop(tmp_path)
    java = (
        "import io.micrometer.core.instrument.Gauge;\n"  # 1
        "import io.micrometer.core.instrument.binder.MeterBinder;\n"  # 2
        "\n"  # 3
        "class QueueMetrics implements MeterBinder {\n"  # 4
        "  public void bindTo(MeterRegistry registry) {\n"  # 5
        '    Gauge.builder("queue.size", queue, q -> { return q.size(); })\n'  # 6
        "        .register(registry);\n"  # 7
        "  }\n"  # 8
        "}\n"
    )
    write(tmp_path, f"{ORDERS}/QueueMetrics.java", java)
    assert found(tmp_path) == [("QueueMetrics.java", 6, 7)]


def test_field_initialisers_and_the_static_metrics_registry_count(tmp_path):
    shop(tmp_path)
    java = (
        "import io.micrometer.core.instrument.Metrics;\n"  # 1
        "import io.micrometer.core.instrument.Timer;\n"  # 2
        "\n"  # 3
        "class Checkout {\n"  # 4
        '  private final Timer timer = Timer.builder("checkout")'
        ".register(Metrics.globalRegistry);\n"  # 5
        '  private final Counter fails = Metrics.counter("checkout.failed");\n'  # 6
        "}\n"
    )
    write(tmp_path, f"{ORDERS}/Checkout.java", java)
    assert found(tmp_path) == [("Checkout.java", 5, 5), ("Checkout.java", 6, 6)]


def test_fully_qualified_micrometer_call_counts_without_an_import(tmp_path):
    shop(tmp_path)
    java = (
        "class Audit {\n"  # 1
        "  void record() {\n"  # 2
        '    io.micrometer.core.instrument.Metrics.counter("audit.events").increment();\n'  # 3
        "  }\n"
        "}\n"
    )
    assert "import" not in java
    write(tmp_path, f"{ORDERS}/Audit.java", java)
    assert found(tmp_path) == [("Audit.java", 3, 3)]


def test_identical_ranges_in_one_file_make_one_candidate(tmp_path):
    shop(tmp_path)
    java = (
        "import io.micrometer.core.instrument.Metrics;\n"
        'class A { void a() { Metrics.counter("a").increment(); '
        'Metrics.counter("b").increment(); } }\n'
    )
    write(tmp_path, f"{ORDERS}/A.java", java)
    assert found(tmp_path) == [("A.java", 2, 2)]


# ------------------------------------------------------------------ negatives


def test_prometheus_registry_dependency_alone_does_not_count(tmp_path):
    shop(tmp_path, orders_pom=pom(dep("micrometer-registry-prometheus", "io.micrometer")))
    assert run(tmp_path) == []


def test_petclinic_common_tags_and_timed_aspect_do_not_count(tmp_path):
    shop(tmp_path)
    write(tmp_path, f"{ORDERS}/config/MetricConfig.java", PETCLINIC_METRIC_CONFIG)
    assert run(tmp_path) == []


def test_comments_and_strings_do_not_count(tmp_path):
    shop(tmp_path)
    java = (
        "import io.micrometer.core.instrument.MeterRegistry;\n"
        "class A {\n"
        '  // @Timed("old")\n'
        '  /* registry.counter("old").increment(); */\n'
        '  String help = "@Counted registry.timer(x)";\n'
        "}\n"
    )
    write(tmp_path, f"{ORDERS}/A.java", java)
    assert run(tmp_path) == []


def test_timer_call_outside_a_micrometer_file_does_not_count(tmp_path):
    shop(tmp_path)
    java = (
        "import io.reactivex.rxjava3.core.Observable;\n"
        "import java.util.concurrent.TimeUnit;\n"
        "\n"
        "class Poller {\n"
        "  void start() { Observable.timer(5, TimeUnit.SECONDS).subscribe(t -> poll()); }\n"
        "}\n"
    )
    write(tmp_path, f"{ORDERS}/Poller.java", java)
    assert run(tmp_path) == []


def test_io_micrometer_in_a_comment_does_not_make_a_micrometer_file(tmp_path):
    shop(tmp_path)
    java = (
        "// see the io.micrometer docs\n"
        "class P {\n  void s() { Observable.timer(5, SECONDS); }\n}\n"
    )
    write(tmp_path, f"{ORDERS}/P.java", java)
    assert run(tmp_path) == []


def test_test_code_does_not_count(tmp_path):
    shop(tmp_path)
    write(tmp_path, "shop-orders/src/test/java/com/shop/OrderResourceTest.java", RESOURCE)
    assert run(tmp_path) == []


# ------------------------------------------------------------------ format and reuse


def test_snippet_is_numbered_from_line_start_for_claude(tmp_path):
    shop(tmp_path)
    write(tmp_path, f"{ORDERS}/Orders.java", BUILDER)
    [c] = run(tmp_path)
    numbered = numbered_snippet(c.to_dict()).split("\n")
    assert numbered[0] == ' 7 |     this.placed = Counter.builder("orders.placed")'
    assert numbered[-1] == "10 |         .register(registry);"


def test_snippet_stays_within_the_limit_and_the_range_stays_whole(tmp_path):
    shop(tmp_path)
    tags = "".join(f'        .tag("k{i}", "v{i}")\n' for i in range(300))
    java = (
        "import io.micrometer.core.instrument.Counter;\n"  # 1
        "class A {\n"  # 2
        "  void a(MeterRegistry r) {\n"  # 3
        '    Counter.builder("big")\n'  # 4
        + tags  # 5-304
        + "        .register(r);\n"  # 305
        "  }\n"
        "}\n"
    )
    write(tmp_path, f"{ORDERS}/A.java", java)
    [c] = run(tmp_path)
    assert (c.line_start, c.line_end) == (4, 305)
    assert c.snippet.endswith("[... truncated]")


def test_a_passed_in_inventory_gives_the_same_candidates(tmp_path):
    shop(tmp_path)
    write(tmp_path, f"{ORDERS}/OrderResource.java", RESOURCE)
    inventory = scan(tmp_path, "shop", COMMIT)
    assert detect(tmp_path, inventory=inventory) == run(tmp_path)
