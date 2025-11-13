import random
import math

# ==========================
# 1. Вхідні дані задачі
# ==========================

# Типи нафти:
# 0 — Light, 1 — Medium, 2 — Heavy

# Матриця сумісності compat[a][b]:
# 2 — нормально сумісні
# 1 — погано сумісні (можна, але штраф)
# 0 — несумісні (великий штраф)
compat = [
    [2, 2, 1],  # a = 0 (Light)
    [2, 2, 0],  # a = 1 (Medium)
    [1, 0, 2],  # a = 2 (Heavy)
]

# Джерела нафти
sources = {
    "S1": {"type": 0, "sulfur": 0.20, "capacity": 80},  # легка, мало сірки
    "S2": {"type": 1, "sulfur": 0.50, "capacity": 70},  # середня
    "S3": {"type": 2, "sulfur": 1.00, "capacity": 60},  # важка
    "S4": {"type": 0, "sulfur": 0.30, "capacity": 50},  # легка, але гірша
}

# Споживачі
consumers = {
    "C1": {"demand": 40, "sulfur_max": 0.40},
    "C2": {"demand": 30, "sulfur_max": 0.30},
    "C3": {"demand": 50, "sulfur_max": 0.60},
    "C4": {"demand": 20, "sulfur_max": 0.50},
    "C5": {"demand": 30, "sulfur_max": 0.80},
}

# Фіксований порядок споживачів у хромосомі
CONSUMER_IDS = ["C1", "C2", "C3", "C4", "C5"]

# Трубопроводи (ребра графа)
edges = {
    "e1":  {"from": "S1", "to": "M1", "capacity": 60, "cost": 2},
    "e2":  {"from": "S2", "to": "M1", "capacity": 40, "cost": 2},
    "e3":  {"from": "S2", "to": "M2", "capacity": 40, "cost": 3},
    "e4":  {"from": "S3", "to": "M2", "capacity": 60, "cost": 2},
    "e5":  {"from": "S4", "to": "M2", "capacity": 50, "cost": 1},

    "e6":  {"from": "M1", "to": "C1", "capacity": 50, "cost": 2},
    "e7":  {"from": "M1", "to": "C2", "capacity": 40, "cost": 2},
    "e8":  {"from": "M1", "to": "M2", "capacity": 50, "cost": 1},

    "e9":  {"from": "M2", "to": "C3", "capacity": 60, "cost": 2},
    "e10": {"from": "M2", "to": "C4", "capacity": 40, "cost": 2},
    "e11": {"from": "M2", "to": "C5", "capacity": 50, "cost": 2},
}

# Кандидатні маршрути для кожного споживача:
# кожен варіант: джерело + список ребер (шлях по мережі)

paths = {
    "C1": [
        # 0: S1 -> M1 -> C1
        {"source": "S1", "edges": ["e1", "e6"]},
        # 1: S2 -> M1 -> C1
        {"source": "S2", "edges": ["e2", "e6"]},
    ],
    "C2": [
        # 0: S1 -> M1 -> C2
        {"source": "S1", "edges": ["e1", "e7"]},
        # 1: S2 -> M1 -> C2
        {"source": "S2", "edges": ["e2", "e7"]},
    ],
    "C3": [
        # 0: S2 -> M2 -> C3
        {"source": "S2", "edges": ["e3", "e9"]},
        # 1: S3 -> M2 -> C3
        {"source": "S3", "edges": ["e4", "e9"]},
        # 2: S4 -> M2 -> C3
        {"source": "S4", "edges": ["e5", "e9"]},
        # 3: S1 -> M1 -> M2 -> C3
        {"source": "S1", "edges": ["e1", "e8", "e9"]},
    ],
    "C4": [
        # 0: S3 -> M2 -> C4
        {"source": "S3", "edges": ["e4", "e10"]},
        # 1: S4 -> M2 -> C4
        {"source": "S4", "edges": ["e5", "e10"]},
        # 2: S1 -> M1 -> M2 -> C4
        {"source": "S1", "edges": ["e1", "e8", "e10"]},
    ],
    "C5": [
        # 0: S3 -> M2 -> C5
        {"source": "S3", "edges": ["e4", "e11"]},
        # 1: S4 -> M2 -> C5
        {"source": "S4", "edges": ["e5", "e11"]},
        # 2: S2 -> M2 -> C5
        {"source": "S2", "edges": ["e3", "e11"]},
    ],
}

# ==========================
# 2. Параметри fitness-функції
# ==========================

# ваги штрафів
ALPHA = 50.0      # за перевищення сірки (м'якше, ніж раніше)
BETA = 1000.0     # за перевищення потужності джерела
GAMMA = 1000.0    # за перевищення пропускної здатності труб
DELTA = 10000.0   # за несумісні типи нафти на одній трубі
ETA = 100.0       # за "погану" сумісність
LAMBDA = 1.0      # за транспортні витрати

BIG_INCOMPAT_PENALTY = 1.0  # масштабується DELTA
POOR_COMP_PENALTY = 1.0     # масштабується ETA


# ==========================
# 3. Оцінка особини (fitness)
# ==========================

def evaluate_individual(individual):
    """
    individual: список довжини len(CONSUMER_IDS),
    кожен елемент = індекс маршруту для відповідного споживача.

    Повертає:
      fitness (float),
      info (dict з деталями для аналізу).
    """

    # Потоки по трубах
    flows = {e_id: 0.0 for e_id in edges}
    # Використання потужностей джерел
    used = {s_id: 0.0 for s_id in sources}
    # Типи нафти, що йдуть по кожній трубі (для сумісності)
    types_on_edge = {e_id: set() for e_id in edges}
    # Хто від кого отримує нафту
    assignment = {}  # consumer -> (source_id, sulfur)

    # Розкодовуємо хромосому
    for idx, cid in enumerate(CONSUMER_IDS):
        route_idx = individual[idx]
        route = paths[cid][route_idx]

        source_id = route["source"]
        demand = consumers[cid]["demand"]
        sulfur_src = sources[source_id]["sulfur"]
        type_src = sources[source_id]["type"]

        assignment[cid] = (source_id, sulfur_src)
        used[source_id] += demand

        for e_id in route["edges"]:
            flows[e_id] += demand
            types_on_edge[e_id].add(type_src)

    # ---- Штрафи ----

    # 1) Перевищення сірки у споживачів
    penalty_sulfur = 0.0
    for cid in CONSUMER_IDS:
        _, sulfur_src = assignment[cid]
        sulfur_max = consumers[cid]["sulfur_max"]
        demand = consumers[cid]["demand"]
        exceed = max(0.0, sulfur_src - sulfur_max)
        penalty_sulfur += exceed * demand

    # 2) Перевищення потужностей джерел
    penalty_sources = 0.0
    for s_id, info in sources.items():
        exceed = max(0.0, used[s_id] - info["capacity"])
        penalty_sources += exceed

    # 3) Перевищення пропускної здатності труб
    penalty_pipes = 0.0
    for e_id, info in edges.items():
        exceed = max(0.0, flows[e_id] - info["capacity"])
        penalty_pipes += exceed

    # 4) Несумісні/погано сумісні типи нафти на одній трубі
    penalty_incompat = 0.0
    penalty_poor = 0.0
    for e_id, types in types_on_edge.items():
        if len(types) <= 1:
            continue

        types_list = list(types)
        has_incompat = False
        has_poor = False

        for i in range(len(types_list)):
            for j in range(i + 1, len(types_list)):
                a, b = types_list[i], types_list[j]
                c = compat[a][b]
                if c == 0:
                    has_incompat = True
                elif c == 1:
                    has_poor = True

        if has_incompat:
            penalty_incompat += flows[e_id] * BIG_INCOMPAT_PENALTY
        if has_poor:
            penalty_poor += flows[e_id] * POOR_COMP_PENALTY

    # 5) Транспортні витрати
    cost_transport = 0.0
    for e_id, info in edges.items():
        cost_transport += flows[e_id] * info["cost"]

    # Загальна "втрата" (чим менше, тим краще)
    loss = (
        ALPHA * penalty_sulfur +
        BETA * penalty_sources +
        GAMMA * penalty_pipes +
        DELTA * penalty_incompat +
        ETA * penalty_poor +
        LAMBDA * cost_transport
    )

    fitness = -loss  # GA максимізує fitness

    info = {
        "flows": flows,
        "used": used,
        "assignment": assignment,
        "penalty_sulfur": penalty_sulfur,
        "penalty_sources": penalty_sources,
        "penalty_pipes": penalty_pipes,
        "penalty_incompat": penalty_incompat,
        "penalty_poor": penalty_poor,
        "cost_transport": cost_transport,
        "loss": loss,
    }

    return fitness, info


# ==========================
# 4. Оператори GA
# ==========================

def random_individual():
    """Згенерувати випадкову особину (хромосому)."""
    genes = []
    for cid in CONSUMER_IDS:
        genes.append(random.randrange(len(paths[cid])))
    return genes


def tournament_select(population, fitnesses, k=3):
    """Турнірний відбір: з k випадкових особин беремо найкращу."""
    best_idx = None
    for _ in range(k):
        i = random.randrange(len(population))
        if best_idx is None or fitnesses[i] > fitnesses[best_idx]:
            best_idx = i
    return population[best_idx][:]


def crossover(parent1, parent2, rate=0.8):
    """Однокрапковий кросовер."""
    if random.random() > rate or len(parent1) < 2:
        return parent1[:], parent2[:]

    point = random.randrange(1, len(parent1))
    child1 = parent1[:point] + parent2[point:]
    child2 = parent2[:point] + parent1[point:]
    return child1, child2


def mutate(individual, rate=0.25):
    """Мутація: для кожного гена з певною ймовірністю міняємо маршрут."""
    for i, cid in enumerate(CONSUMER_IDS):
        if random.random() < rate:
            n_opts = len(paths[cid])
            if n_opts > 1:
                new_val = random.randrange(n_opts)
                tries = 0
                while new_val == individual[i] and tries < 5:
                    new_val = random.randrange(n_opts)
                    tries += 1
                individual[i] = new_val


# ==========================
# 5. Основний цикл GA
# ==========================

def ga_run(pop_size=60, generations=80,
           crossover_rate=0.8, mutation_rate=0.25, tournament_k=3):
    # Початкова популяція
    population = [random_individual() for _ in range(pop_size)]

    best_overall = None
    best_overall_fit = -math.inf
    best_overall_info = None

    for gen in range(generations):
        fitnesses = []
        infos = []

        # Оцінюємо популяцію
        for ind in population:
            f, info = evaluate_individual(ind)
            fitnesses.append(f)
            infos.append(info)

        # Найкращий у цьому поколінні
        gen_best_idx = max(range(len(population)), key=lambda i: fitnesses[i])
        gen_best_fit = fitnesses[gen_best_idx]
        gen_best_info = infos[gen_best_idx]

        # Глобально найкращий (для логів)
        if gen_best_fit > best_overall_fit:
            best_overall_fit = gen_best_fit
            best_overall = population[gen_best_idx][:]
            best_overall_info = gen_best_info

        if gen % 10 == 0 or gen == generations - 1:
            print(
                f"Покоління {gen:3d}: "
                f"best_gen_fitness = {gen_best_fit:.2f}, "
                f"best_overall_fitness = {best_overall_fit:.2f}, "
                f"best_overall_loss = {best_overall_info['loss']:.2f}"
            )

        # Нова популяція (без елітизму)
        new_population = []
        while len(new_population) < pop_size:
            p1 = tournament_select(population, fitnesses, k=tournament_k)
            p2 = tournament_select(population, fitnesses, k=tournament_k)
            c1, c2 = crossover(p1, p2, rate=crossover_rate)
            mutate(c1, rate=mutation_rate)
            mutate(c2, rate=mutation_rate)
            new_population.append(c1)
            if len(new_population) < pop_size:
                new_population.append(c2)

        population = new_population

    # Оцінюємо фінальну популяцію
    final_fitnesses = []
    final_infos = []
    for ind in population:
        f, info = evaluate_individual(ind)
        final_fitnesses.append(f)
        final_infos.append(info)

    # Знаходимо найкращий fitness у фінальному поколінні
    best_fit = max(final_fitnesses)

    # Беремо всі рішення, які не гірші за (best_fit - margin)
    margin = 200.0  # "коридор" навколо найкращих
    candidates = [
        i for i, f in enumerate(final_fitnesses)
        if f >= best_fit - margin
    ]

    # Випадковим чином вибираємо одне з "майже найкращих"
    chosen_idx = random.choice(candidates)
    chosen_ind = population[chosen_idx]
    chosen_fit = final_fitnesses[chosen_idx]
    chosen_info = final_infos[chosen_idx]

    return chosen_ind, chosen_fit, chosen_info


# ==========================
# 6. Допоміжний вивід рішення
# ==========================

def print_solution(individual, info):
    print("\n=== Найкраще знайдене (обране) рішення ===")
    print("Хромосома (індекси маршрутів для [C1,C2,C3,C4,C5]):")
    print(" ", individual)
    print(f"Fitness = {info and -info['loss']:.2f}  (loss = {info['loss']:.2f})\n")

    print("Розподіл споживачів по джерелах і маршрутах:")
    for idx, cid in enumerate(CONSUMER_IDS):
        route_idx = individual[idx]
        route = paths[cid][route_idx]
        src_id = route["source"]
        sulfur_src = sources[src_id]["sulfur"]
        demand = consumers[cid]["demand"]
        sulfur_max = consumers[cid]["sulfur_max"]

        print(f"- {cid}: попит {demand}, S_max={sulfur_max}")
        print(f"    Джерело: {src_id} (тип={sources[src_id]['type']}, S={sulfur_src})")
        print(f"    Маршрут: {' -> '.join(route['edges'])}")
        if sulfur_src > sulfur_max:
            print(f"    ⚠ Перевищення по сірці на {sulfur_src - sulfur_max:.2f}")
        print()

    print("Використання джерел:")
    for s_id, used in info["used"].items():
        cap = sources[s_id]["capacity"]
        print(f"  {s_id}: {used:.1f} / {cap}  ({'OK' if used <= cap else 'ПЕРЕВИЩЕННЯ!'})")

    print("\nПотоки по трубах:")
    for e_id, f in info["flows"].items():
        cap = edges[e_id]["capacity"]
        print(f"  {e_id}: {f:.1f} / {cap}  ({'OK' if f <= cap else 'ПЕРЕВИЩЕННЯ!'})")

    print("\nШтрафи та витрати:")
    print(f"  penalty_sulfur    = {info['penalty_sulfur']:.2f}")
    print(f"  penalty_sources   = {info['penalty_sources']:.2f}")
    print(f"  penalty_pipes     = {info['penalty_pipes']:.2f}")
    print(f"  penalty_incompat  = {info['penalty_incompat']:.2f}")
    print(f"  penalty_poor      = {info['penalty_poor']:.2f}")
    print(f"  cost_transport    = {info['cost_transport']:.2f}")
    print(f"  Загальний loss    = {info['loss']:.2f}")


# ==========================
# 7. Точка входу
# ==========================

if __name__ == "__main__":
    import time
    random.seed(time.time())  # кожен запуск — інша "еволюція"

    best, best_fit, best_info = ga_run(
        pop_size=60,
        generations=80,
        crossover_rate=0.8,
        mutation_rate=0.25,
        tournament_k=3,
    )

    print_solution(best, best_info)
