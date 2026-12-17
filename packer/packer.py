"""Модуль расчёта упаковки. Не открывает окна, не ходит в БД."""

PACKAGE_CAPACITY_MB = 10


def pack_v1(sizes):
    """V1: файлы по порядку в последний пакет, если влезают; иначе новый."""
    if not isinstance(sizes, list) or not sizes:
        return {"ok": False, "reason": "Список файлов пуст"}

    for i, s in enumerate(sizes):
        if not isinstance(s, int):
            return {"ok": False, "reason": f"Файл #{i+1}: размер должен быть целым"}
        if s <= 0:
            return {"ok": False, "reason": f"Файл #{i+1}: неверный размер ({s})"}
        if s > PACKAGE_CAPACITY_MB:
            return {"ok": False,
                    "reason": f"Файл #{i+1}: {s} МБ больше лимита {PACKAGE_CAPACITY_MB} МБ"}

    packages = []
    current = []
    current_size = 0
    for s in sizes:
        if current_size + s <= PACKAGE_CAPACITY_MB:
            current.append(s)
            current_size += s
        else:
            packages.append(current)
            current = [s]
            current_size = s
    if current:
        packages.append(current)

    return {"ok": True, "packages": packages, "sizes": [sum(p) for p in packages]}
def pack_v2(sizes):
    """V2: каждый файл кладём в первый подходящий пакет по порядку."""
    if not isinstance(sizes, list) or not sizes:
        return {"ok": False, "reason": "Список файлов пуст"}
    for i, s in enumerate(sizes):
        if not isinstance(s, int) or s <= 0:
            return {"ok": False, "reason": f"Файл #{i+1}: неверный размер"}
        if s > PACKAGE_CAPACITY_MB:
            return {"ok": False, "reason": f"Файл #{i+1}: больше лимита"}

    packages = []
    for s in sizes:
        placed = False
        for p in packages:
            if sum(p) + s <= PACKAGE_CAPACITY_MB:
                p.append(s)
                placed = True
                break
        if not placed:
            packages.append([s])

    return {"ok": True, "packages": packages, "sizes": [sum(p) for p in packages]}