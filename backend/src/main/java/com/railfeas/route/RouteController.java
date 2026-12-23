package com.railfeas.route;

import com.railfeas.calc.Coastline;
import com.railfeas.calc.MountainCost;
import com.railfeas.calc.MountainDetour;
import com.railfeas.calc.MountainPlans;
import com.railfeas.calc.MountainTunnelKm;
import com.railfeas.calc.RestrictedZones;
import com.railfeas.calc.Terrain;
import com.railfeas.calc.WaterBodies;
import com.railfeas.calc.WaterDetour;
import com.railfeas.common.ApiException;
import com.railfeas.common.ModeType;
import com.railfeas.common.StructureType;
import com.railfeas.geo.Haversine;
import com.railfeas.reference.CostStandard;
import com.railfeas.reference.CostStandardRepository;
import com.railfeas.reference.ModeCapacity;
import com.railfeas.reference.ModeCapacityRepository;
import com.railfeas.reference.RestrictedZoneRepository;
import com.railfeas.scenario.ScenarioDto;
import com.railfeas.scenario.ScenarioService;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Function;
import java.util.stream.Collectors;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/**
 * 그린 선형을 고치는 **제안**만 한다 — 저장하지 않는다. 화면이 「돌아가는 선형으로 바꾸기」 를
 * 눌렀을 때 이 결과로 점을 바꾸고, 저장·계산은 평소처럼 사용자가 한다.
 *
 * `waterKm` 은 **그린 선 그대로** 물 위를 지나는 길이다(강·호수). 교량 할증을 못 넣은 몫이 얼마나
 * 되는지 보여 준다. 우회를 적용하면 다음 요청에서 새 선으로 다시 잰다.
 *
 * **지하(`UNDERGROUND`)는 우회를 제안하지 않는다** — 지하철은 호수 밑을 그대로 지나면 된다.
 * 돌아가라고 하면 틀린 안내다. 고가·지상은 물 위를 지나려면 다리가 필요하므로 제안한다.
 * `waterKm` 은 구조와 상관없이 준다(지하면 하저터널 할증이 없다는 것을 알려야 한다).
 * 구조가 비어 오면 지상 쪽으로 보고 제안한다 — 예전 요청이 조용히 제안을 잃지 않게.
 *
 * `/mountain` 은 **35‰ 보다 가파른 산**을 지나는 구간과 두 안(뚫기·돌아가기)을 준다. 규칙은 호수와 같다 —
 * 지하는 안내하지 않고, 바꾸는 것은 사용자다. 지형 타일이 없으면 `available: false` 로 꺼진다(「산 없음」 이
 * 아니다). 노선 길이 상한은 저장·계산과 같다(`ScenarioService.MAX_ROUTE_KM`).
 */
@io.swagger.v3.oas.annotations.tags.Tag(name = "선형 제안")
@RestController
@RequestMapping("/api/route")
public class RouteController {

    /** 그린 선({@code line})의 점 상한 — 1,000km 노선의 역(트램 약 1,160개)과 꺾임이 다 들어간다. 판단값 */
    static final int MAX_LINE_POINTS = 2_000;
    /** 그린 선의 길이 상한(km). 역에 들러 찍은 선보다 길어지므로 노선 상한의 두 배까지 받는다. 판단값 */
    static final double MAX_LINE_KM = 2_000;

    /**
     * points — 사용자가 찍은 점. <b>우회 제안은 이것으로만</b> 만든다(「바꾸기」 하면 새 점이 된다).
     * line — 지도에 지금 그려진 선(철도 행은 역을 잇는 선). <b>보여 주는 값</b>(물 위 길이·터널·지나는 구역)을 이것으로 잰다. 없으면 points 와 같다
     *
     * <p>둘을 가르는 이유(12-23): 역을 끼운 선 하나로 다 물었더니 역이 50개를 넘으면 400 이라 안내가 통째로 사라졌고, 구간이 역 사이(약 1km)로
     * 쪼개져 1.5배 판정에 걸려 제안이 대부분 없어졌으며, 「바꾸기」 를 누르면 역이 모두 경유점으로 굳었다
     */
    public record DetourRequest(
            @NotNull @Size(min = 2, max = 50) List<ScenarioDto.@Valid PointRequest> points,
            StructureType structure,
            @Size(min = 2, max = MAX_LINE_POINTS) List<ScenarioDto.@Valid PointRequest> line) {

        DetourRequest(List<ScenarioDto.PointRequest> points, StructureType structure) {
            this(points, structure, null);
        }
    }

    public record Point(BigDecimal latitude, BigDecimal longitude) {
    }

    public record DetourResponse(List<Point> points, List<WaterDetour.Crossing> crossings,
                                 List<WaterBodies.Span> waterKm) {
    }

    /**
     * available — 지형 자료가 있나. points — 돌아갈 수 있는 구간을 돌아간 선. roadTunnelKm — 도로(BRT) 기울기로 잰 터널 km.
     * alternatives — 그린 선({@code line})이 따로 왔을 때만: 찍은 점 기준 산 구간(돌아가는 안의 근거). 그때 mountains 는 그린 선의 터널만 말한다
     * modePlans — 손익분기가 철도 공통값과 크게 달라 따로 따진 수단의 안({@link MountainCost#OWN_PLAN}, 지금은 트램)
     */
    public record MountainResponse(boolean available, List<Point> points, List<MountainDetour.Mountain> mountains,
                                   List<MountainCost.Delta> deltas, Double roadTunnelKm, List<ModePlan> modePlans,
                                   List<MountainDetour.Mountain> alternatives) {
    }

    /**
     * 지나는 확인 필요 구역(노선을 따라 닿는 순)과 피해 가는 선형. points 는 피할 수 있는 구역만 돌아간 선이다(못 피한 구역은 그대로).
     * 구조와 상관없이 준다 — 문화재·상수원 구역은 지하 굴착이 문제다
     */
    public record ZoneResponse(List<Point> points, List<RestrictedZones.Zone> zones, List<WaterDetour.Crossing> crossings) {
    }

    /** 한 수단만의 손익분기로 다시 따진 안 — 화면은 비교표에서 이 수단 행을 고르면 공통 안 대신 이것을 보인다 */
    public record ModePlan(ModeType mode, List<Point> points, List<MountainDetour.Mountain> mountains,
                           List<MountainCost.Delta> deltas, List<MountainDetour.Mountain> alternatives) {
    }

    private final WaterDetour detour;
    private final WaterBodies water;
    private final Coastline coast;
    private final Terrain terrain;
    private final CostStandardRepository standards;
    private final ModeCapacityRepository capacities;
    private final MountainPlans plans;
    private final RestrictedZoneRepository restricted;

    /** 해안선 없이 — 물 위 구간에 바다가 안 든다 */
    public RouteController(WaterDetour detour, WaterBodies water, Terrain terrain,
                           CostStandardRepository standards, ModeCapacityRepository capacities,
                           MountainPlans plans, RestrictedZoneRepository restricted) {
        this(detour, water, null, terrain, standards, capacities, plans, restricted);
    }

    @org.springframework.beans.factory.annotation.Autowired
    public RouteController(WaterDetour detour, WaterBodies water, Coastline coast, Terrain terrain,
                           CostStandardRepository standards, ModeCapacityRepository capacities,
                           MountainPlans plans, RestrictedZoneRepository restricted) {
        this.restricted = restricted;
        this.detour = detour;
        this.water = water;
        this.coast = coast;
        this.terrain = terrain;
        this.standards = standards;
        this.capacities = capacities;
        this.plans = plans;
    }

    @PostMapping("/detour")
    public DetourResponse detour(@Valid @RequestBody DetourRequest request) {
        ScenarioService.lengthOf(request.points());
        List<double[]> route = coords(request.points());
        List<WaterBodies.Span> spans = waterSpans(drawn(request, route));
        // 그린 선이 호수를 안 지나면 돌아갈 것도 없다 — 찍은 직선만 스치는 호수를 「위를 지납니다」 라고 하지 않는다
        boolean lake = request.line() == null || spans.stream().anyMatch(s -> WaterBodies.LAKE.equals(s.kind()));
        WaterDetour.Plan plan = request.structure() == StructureType.UNDERGROUND || !lake
                ? new WaterDetour.Plan(route, List.of())
                : detour.plan(route);
        return new DetourResponse(points(plan.points()), plan.crossings(), spans);
    }

    /** 호수·강에 바다(해안선 자료가 있으면)를 더해 긴 순서로 — 강 하구에서 겹치는 토막은 강으로만 센다 */
    private List<WaterBodies.Span> waterSpans(List<double[]> route) {
        List<WaterBodies.Span> spans = new java.util.ArrayList<>(water.onWater(route));
        if (coast != null) {
            coast.seaSpan(route, water::contains).ifPresent(spans::add);
            spans.sort((a, b) -> Double.compare(b.km(), a.km()));
        }
        return spans;
    }

    @PostMapping("/mountain")
    public MountainResponse mountain(@Valid @RequestBody DetourRequest request) {
        ScenarioService.lengthOf(request.points());
        List<double[]> route = coords(request.points());
        List<double[]> line = drawn(request, route);
        if (!terrain.available()) {
            return new MountainResponse(false, points(route), List.of(), List.of(), null, List.of(), null);
        }
        if (request.structure() == StructureType.UNDERGROUND) {
            return new MountainResponse(true, points(route), List.of(), List.of(), null, List.of(), null);
        }
        List<CostStandard> active = standards.findByActiveTrue();
        Double common = MountainCost.breakEven(active);
        MountainDetour.Plan shown = plans.plan(line, terrain, common);
        Map<ModeType, ModeCapacity> byMode = capacities.findAll().stream()
                .collect(Collectors.toMap(ModeCapacity::getModeType, Function.identity()));
        // 도로는 철도보다 가파르게 오르므로 철도 산 구간이 없으면 도로도 없다
        if (shown.mountains().isEmpty()) {
            return new MountainResponse(true, points(route), List.of(), List.of(), 0.0, List.of(), null);
        }
        Double road = MountainTunnelKm.roadKm(line, terrain);
        boolean split = request.line() != null;
        // 트램은 땅 위 단가가 싸 터널 추가분이 km단가를 넘는다(손익분기 약 1.08 — 철도 공통값 약 0.004) — 공통 안은
        // 거의 돌지 않아 트램에 이득인 우회가 묻혔다(11-12 사용자 요청). 표 건설비는 그린 노선 그대로라 바뀌지 않는다
        List<ModePlan> own = new ArrayList<>();
        for (ModeType mode : MountainCost.OWN_PLAN) {
            Double breakEven = MountainCost.breakEven(active, mode);
            if (breakEven == null) {
                continue;
            }
            List<CostStandard> rows = active.stream().filter(s -> s.getModeType() == mode).toList();
            MountainAnswer a = answer(plans.plan(route, terrain, breakEven), split ? shown : null, rows, byMode, road);
            own.add(new ModePlan(mode, a.points(), a.mountains(), a.deltas(), a.alternatives()));
        }
        MountainAnswer a = answer(split ? plans.plan(route, terrain, common) : shown, split ? shown : null, active, byMode, road);
        return new MountainResponse(true, a.points(), a.mountains(), a.deltas(), road, own, a.alternatives());
    }

    private record MountainAnswer(List<Point> points, List<MountainDetour.Mountain> mountains,
                                  List<MountainCost.Delta> deltas, List<MountainDetour.Mountain> alternatives) {
    }

    /**
     * 돌아가는 안(suggested — 찍은 점)과 지도에 그린 선의 터널(shown)을 한 답으로. shown 이 null 이면 둘이 같은 선이다.
     * 뚫는 비용은 그린 선의 것(비교표 건설비와 같다), 돌아가는 비용은 거기에 찍은 점에서 잰 <b>차액</b>을 더한 값이다
     */
    private static MountainAnswer answer(MountainDetour.Plan suggested, MountainDetour.Plan shown, List<CostStandard> rows,
                                         Map<ModeType, ModeCapacity> byMode, Double road) {
        List<MountainCost.Delta> deltas = MountainCost.deltas(suggested, rows, byMode, road);
        if (shown == null) {
            return new MountainAnswer(points(suggested.points()), suggested.mountains(), deltas, null);
        }
        // 역에 들르느라 굽은 선을 「펴는」 것은 산을 돌아가는 안이 아니다 — 그린 선에서는 터널만 읽는다
        List<MountainDetour.Mountain> tunnels = shown.mountains().stream()
                .map(m -> new MountainDetour.Mountain(m.index(), m.tunnelKm(), false, false, 0, null, m.pieces())).toList();
        List<MountainCost.Delta> drawn = MountainCost.deltas(new MountainDetour.Plan(shown.points(), tunnels), rows, byMode, road);
        List<MountainCost.Delta> merged = new ArrayList<>();
        for (int i = 0; i < drawn.size(); i++) {
            MountainCost.Delta d = drawn.get(i), s = deltas.get(i);      // 같은 rows 로 만들어 순서가 같다
            Long detourCost = s.detourExtraCost() == null || s.tunnelExtraCost() == null ? s.detourExtraCost()
                    : Long.valueOf(d.tunnelExtraCost() + s.detourExtraCost() - s.tunnelExtraCost());
            merged.add(new MountainCost.Delta(d.mode(), d.structure(), d.tunnelExtraCost(), detourCost, s.detourExtraMin()));
        }
        return new MountainAnswer(points(suggested.points()), tunnels, merged, suggested.mountains());
    }

    /** 확인 필요 구역 — 선이 원을 지나면 알리고 피해 가는 선형을 제안한다(11-12 사용자 요청). 바꾸는 것은 사용자다 */
    @PostMapping("/zones")
    public ZoneResponse zones(@Valid @RequestBody DetourRequest request) {
        ScenarioService.lengthOf(request.points());
        List<double[]> route = coords(request.points());
        List<RestrictedZones.Zone> all = RestrictedZones.of(restricted.findAll());
        List<RestrictedZones.Zone> hit = RestrictedZones.crossed(drawn(request, route), all);
        if (hit.isEmpty()) {
            return new ZoneResponse(points(route), List.of(), List.of());
        }
        // 지나는 구역만이 아니라 둘레 구역도 막는다 — 돌아간 길이 옆 구역으로 들어가지 않게(호수와 같다)
        WaterDetour.Plan plan = RestrictedZones.detour(all).plan(route);
        return new ZoneResponse(points(plan.points()), hit, plan.crossings());
    }

    /** 지도에 그린 선 — 안 왔으면 찍은 선 그대로 */
    private static List<double[]> drawn(DetourRequest request, List<double[]> route) {
        if (request.line() == null) {
            return route;
        }
        List<double[]> line = coords(request.line());
        if (Haversine.totalLengthKm(line) > MAX_LINE_KM) {
            throw new ApiException(HttpStatus.BAD_REQUEST, "그린 선이 너무 깁니다");
        }
        return line;
    }

    private static List<double[]> coords(List<ScenarioDto.PointRequest> requests) {
        return requests.stream()
                .map(p -> new double[]{p.latitude().doubleValue(), p.longitude().doubleValue()})
                .toList();
    }

    private static List<Point> points(List<double[]> line) {
        return line.stream().map(p -> new Point(scale(p[0]), scale(p[1]))).toList();
    }

    private static BigDecimal scale(double v) {
        return BigDecimal.valueOf(v).setScale(7, RoundingMode.HALF_UP);
    }
}
