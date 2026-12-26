"""C# overloads in request order, then declaration order within the source file."""
from python.formats import csharp
from python.kernel.errors import AppError


def select(text, names):
    try:
        data, methods = csharp.methods(text)
    except csharp.ParserUnavailable:
        raise AppError('unavailable', 'Недоступен синтаксический разбор C#.',
                       hint='Для запуска из исходников установите зависимости из requirements-mcp.txt.') from None
    except csharp.IncompleteSource:
        raise AppError('invalid_input', 'Не удалось определить границы методов C#.',
                       hint='Проверьте синтаксис файла. Для чтения используйте search и read.') from None
    if not names:
        return {'names': [m.name for m in methods]}
    by_name = {}
    for method in methods:
        by_name.setdefault(method.name, []).append(method)
    return {'functions': [m.excerpt(data) for name in names for m in by_name.get(name, ())],
            'missing': [name for name in names if name not in by_name]}
