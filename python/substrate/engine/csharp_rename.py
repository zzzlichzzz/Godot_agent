"""ADR-0155: compile only the fixed inspector, never a project or a project tool."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from python.kernel.errors import AppError


GODOT_SHARP = 'ba7312b7b365cf94c90637726985ea275b6fc1cb3826273bf941efc85c96baaa'
ROSLYN = ('Microsoft.CodeAnalysis.dll', 'Microsoft.CodeAnalysis.CSharp.dll')
PLATFORM = ('System.Runtime', 'System.Collections', 'System.Linq', 'System.Text.Json', 'System.Console',
            'System.Collections.Immutable', 'System.Memory', 'System.Text.Encoding.Extensions', 'System.Threading')


def _latest(folder):
    choices = [p for p in folder.iterdir() if re.fullmatch(r'10\.0\.\d+', p.name)]
    if not choices:
        raise FileNotFoundError
    return max(choices, key=lambda p: int(p.name.split('.')[-1]))


def _install(work):
    roots = ('C:/Program Files/dotnet',) if os.name == 'nt' else ('/usr/share/dotnet', '/usr/lib/dotnet')
    for root in map(Path, roots):
        try:
            compiler = _latest(root / 'sdk') / 'Roslyn/bincore'
            refs = _latest(root / 'packs/Microsoft.NETCore.App.Ref') / 'ref/net10.0'
            if (compiler / 'csc.dll').is_file() and refs.is_dir():
                break
        except OSError:
            continue
    else:
        raise FileNotFoundError
    for name in ROSLYN:
        (work / name).write_bytes((compiler / name).read_bytes())
    (work / 'Inspector.cs').write_bytes(INSPECTOR.encode('utf-8'))
    (work / 'Inspector.runtimeconfig.json').write_text(json.dumps(dict(runtimeOptions=dict(
        tfm='net10.0', framework=dict(name='Microsoft.NETCore.App', version='10.0.0')))), 'ascii')
    return root / ('dotnet.exe' if os.name == 'nt' else 'dotnet'), compiler / 'csc.dll', refs


def _metadata(work):
    editor = Path(os.environ.get('GODOT_AGENT_GODOT_BIN', ''))
    if not editor.is_absolute() or not editor.is_file():
        raise FileNotFoundError
    dll = editor.resolve().parent / 'GodotSharp/Api/Release/GodotSharp.dll'
    with dll.open('rb') as stream:
        raw = stream.read(32 * 1024 * 1024)
    if hashlib.sha256(raw).hexdigest() != GODOT_SHARP:
        raise FileNotFoundError
    (work / 'GodotSharp.dll').write_bytes(raw)


def _run(work, data):
    _metadata(work)
    host, csc, refs = _install(work)
    env = {key: os.environ[key] for key in ('SystemRoot', 'WINDIR') if key in os.environ}
    env.update(TEMP=str(work), TMP=str(work), TMPDIR=str(work), HOME=str(work), DOTNET_CLI_HOME=str(work),
               DOTNET_CLI_TELEMETRY_OPTOUT='1', DOTNET_EnableDiagnostics='0', DOTNET_NOLOGO='1',
               DOTNET_MULTILEVEL_LOOKUP='0', DOTNET_GCHeapHardLimit='20000000')
    options = dict(cwd=work, timeout=20, env=env, stderr=subprocess.DEVNULL,
                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    subprocess.check_call([str(host), str(csc), '-noconfig', '-nostdlib+', '-target:exe', '-out:Inspector.dll',
                           *('-r:' + str(refs / (n + '.dll')) for n in PLATFORM), *('-r:' + n for n in ROSLYN),
                           'Inspector.cs'], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, **options)
    try:
        result = subprocess.check_output([str(host), 'Inspector.dll', str(refs)], input=data, **options)
    except subprocess.CalledProcessError as exc:
        if exc.returncode != 2:
            raise
        raise AppError('invalid_input', 'Roslyn не подтвердил привязки класса C# до и после переименования.',
                       hint='Проверьте имя скрипта, partial, ошибки компиляции, директивы и занятое имя типа.') from None
    if len(result) > 1_000_000:
        raise ValueError
    return json.loads(result)


def rename_type(texts, source, destination):
    old, new = Path(source).stem, Path(destination).stem
    if (not all(re.fullmatch(r'[A-Za-z_][A-Za-z_0-9]*', s) for s in (old, new))
            or len(texts) > 256 or sum(map(len, texts.values())) > 2_000_000
            or any(Path(p).stem == new for p in texts)):
        raise AppError('invalid_input', 'Имя типа C# занято, некорректно или превышен лимит анализа.')
    paths = list(texts)
    request = dict(Old=old, New=new, Index=paths.index(source), Sources=list(texts.values()))
    try:
        with TemporaryDirectory(prefix='godot-agent-roslyn-') as folder:
            offsets = _run(Path(folder), json.dumps(request).encode('ascii'))
        if not isinstance(offsets, list) or len(offsets) != len(paths) or not offsets[request['Index']]:
            raise ValueError
        edits, remaining = {}, 100000
        for path, spans in zip(paths, offsets):
            if not isinstance(spans, list) or len(spans) > remaining:
                raise ValueError
            remaining -= len(spans)
            if not spans:
                continue
            # Roslyn reports UTF-16 code units. Validate every original token before slicing.
            raw, token = texts[path].encode('utf-16-le'), old.encode('utf-16-le')
            parts, end = [], 0
            for start in spans:
                if type(start) is not int or not 0 <= start < len(raw) // 2:
                    raise ValueError
                pos = start * 2
                if pos < end or raw[pos:pos+len(token)] != token:
                    raise ValueError
                parts.extend((raw[end:pos], new.encode('utf-16-le')))
                end = pos + len(token)
            edits[path] = (b''.join([*parts, raw[end:]]).decode('utf-16-le'), len(spans))
        return edits
    except (ValueError, TypeError, OSError, subprocess.SubprocessError):
        raise AppError('unavailable', 'Недоступна проверка привязок C# через Roslyn.',
                       hint='Нужны системный .NET SDK 10 и редактор Godot 4.8 .NET с GodotSharp.') from None


INSPECTOR = r'''
using System;
using System.Collections.Generic;
using System.Linq;
using System.Text.Json;
using Microsoft.CodeAnalysis;
using Microsoft.CodeAnalysis.CSharp;
using Microsoft.CodeAnalysis.CSharp.Syntax;
using Microsoft.CodeAnalysis.Text;

record Request(string Old, string New, int Index, string[] Sources);

static class Inspector {
    static bool Same(ISymbol a, ISymbol b) => SymbolEqualityComparer.Default.Equals(a, b);
    static void Require(bool ok) { if (!ok) throw new InvalidOperationException(); }

    static bool IsTarget(SemanticModel model, SyntaxToken token, INamedTypeSymbol target) {
        var parent = token.Parent;
        if (parent is ClassDeclarationSyntax cls && cls.Identifier == token)
            return Same(model.GetDeclaredSymbol(cls), target);
        if (parent is ConstructorDeclarationSyntax or DestructorDeclarationSyntax)
            return Same(model.GetDeclaredSymbol(parent)?.ContainingType, target);
        if (parent is not SimpleNameSyntax name) return false;
        if (name is IdentifierNameSyntax id && model.GetAliasInfo(id) != null) return false;
        var info = model.GetSymbolInfo(name);
        Require(info.CandidateReason == CandidateReason.None);
        var symbol = info.Symbol;
        if (symbol is IMethodSymbol method && method.MethodKind == MethodKind.Constructor)
            symbol = method.ContainingType;
        return Same(symbol, target);
    }

    static (List<int>[] offsets, List<int> indices, string space) Inspect(
            CSharpCompilation compilation, int index, string name, string forbidden) {
        Require(!compilation.GetDiagnostics().Any(d => d.Severity == DiagnosticSeverity.Error));
        var trees = compilation.SyntaxTrees.ToArray();
        var script = trees[index];
        var cls = script.GetRoot().DescendantNodes().OfType<ClassDeclarationSyntax>()
            .Single(c => c.Identifier.ValueText == name && c.Parent is CompilationUnitSyntax or BaseNamespaceDeclarationSyntax);
        var target = compilation.GetSemanticModel(script).GetDeclaredSymbol(cls);
        Require(!target.IsGenericType && !target.IsAbstract && !target.IsFileLocal &&
                target.DeclaredAccessibility == Accessibility.Public && cls.Modifiers.Any(SyntaxKind.PartialKeyword));
        Require(!target.GetAttributes().Any(a => a.AttributeClass?.Name is "GlobalClassAttribute" or "ScriptPathAttribute"));
        var root = compilation.GetTypeByMetadataName("Godot.GodotObject");
        Require(root != null && root.ContainingAssembly.Name == "GodotSharp");
        var parent = target.BaseType;
        while (parent != null && !Same(parent, root)) parent = parent.BaseType;
        Require(parent != null);
        var positions = new List<int>[trees.Length];
        var indices = new List<int>();
        int ordinal = 0, declarations = 0;
        for (int i = 0; i < trees.Length; i++) {
            var model = compilation.GetSemanticModel(trees[i]);
            var syntax = trees[i].GetRoot();
            Require(!syntax.ContainsDirectives);
            positions[i] = new List<int>();
            foreach (var token in syntax.DescendantTokens()) {
                ordinal++;
                if (!token.IsKind(SyntaxKind.IdentifierToken)) {
                    if (token.Value is string text && (text == name || text.EndsWith("." + name))) Require(false);
                    continue;
                }
                Require(token.ValueText != forbidden);
                if (token.ValueText != name || !IsTarget(model, token, target)) continue;
                Require(token.Text == name);
                if (token.Parent is ClassDeclarationSyntax) declarations++;
                indices.Add(ordinal);
                Require(indices.Count <= 100000);
                positions[i].Add(token.SpanStart);
            }
        }
        Require(declarations == target.DeclaringSyntaxReferences.Length);
        return (positions, indices, target.ContainingNamespace.ToDisplayString());
    }

    static int Main(string[] args) {
        try {
            var r = JsonSerializer.Deserialize<Request>(Console.ReadLine());
            Require(SyntaxFacts.GetKeywordKind(r.New) == SyntaxKind.None &&
                    SyntaxFacts.GetContextualKeywordKind(r.New) == SyntaxKind.None);
            var refs = System.IO.Directory.GetFiles(args[0], "*.dll").Append("GodotSharp.dll")
                .Select(path => MetadataReference.CreateFromFile(path)).ToArray();
            var options = new CSharpCompilationOptions(OutputKind.DynamicallyLinkedLibrary, concurrentBuild: false);
            var trees = r.Sources.Select(s => CSharpSyntaxTree.ParseText(s)).ToArray();
            var first = Inspect(CSharpCompilation.Create("Probe", trees, refs, options), r.Index, r.Old, r.New);
            for (int i = 0; i < trees.Length; i++) {
                var changes = first.offsets[i].Select(start => new TextChange(new TextSpan(start, r.Old.Length), r.New));
                trees[i] = CSharpSyntaxTree.ParseText(trees[i].GetText().WithChanges(changes));
            }
            var last = Inspect(CSharpCompilation.Create("Probe", trees, refs, options), r.Index, r.New, null);
            Require(first.space == last.space && first.indices.SequenceEqual(last.indices));
            Console.Write(JsonSerializer.Serialize(first.offsets));
            return 0;
        } catch (Exception) { return 2; }
    }
}
'''
