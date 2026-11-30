@tool
extends Node
## Existing release-note rendering, separated from installation IO.
const _LINK_MARK := "\u0001"
const _HR_LINE := "\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500\u2500"
const _BULLET := "\u2022"

static func _new_regexes() -> Array:
	var link := RegEx.new()
	link.compile("\\[([^\\]]*)\\]\\(([^)\\s]+)\\)")
	var bold := RegEx.new()
	bold.compile("\\*\\*([^*]+)\\*\\*")
	var code := RegEx.new()
	code.compile("`([^`]+)`")
	var head := RegEx.new()
	head.compile("^\\s*(#{1,6})\\s+(.*)$")
	var bullet := RegEx.new()
	bullet.compile("^(\\s*)[-*+]\\s+(.*)$")
	return [link, bold, code, head, bullet]

static func markdown_to_bbcode(md: String) -> String:
	if md.strip_edges() == "":
		return ""
	var regexes := _new_regexes()
	var links: Array[String] = []
	var text := _escape_brackets(_extract_links(md, regexes[0], links))
	var out: Array[String] = []
	for raw_line in text.split("\n"):
		out.append(_convert_release_line(raw_line, regexes[1], regexes[2], regexes[3], regexes[4]))
	var result := "\n".join(out)
	for i in range(links.size() - 1, -1, -1):
		result = result.replace(_LINK_MARK + str(i) + _LINK_MARK, links[i])
	return result

static func _extract_links(text: String, link_re: RegEx, links: Array[String]) -> String:
	var out := ""
	var cursor := 0
	while cursor < text.length():
		var match := link_re.search(text, cursor)
		if match == null:
			break
		out += text.substr(cursor, match.get_start() - cursor)
		links.append("[url=%s]%s[/url]" % [match.get_string(2), match.get_string(1)])
		out += _LINK_MARK + str(links.size() - 1) + _LINK_MARK
		cursor = match.get_end()
	return out + text.substr(cursor)

static func _escape_brackets(text: String) -> String:
	var out := ""
	for i in range(text.length()):
		var ch := text[i]
		if ch == "[":
			out += "[lb]"
		elif ch == "]":
			out += "[rb]"
		else:
			out += ch
	return out

static func _convert_release_line(raw_line: String, bold_re: RegEx, code_re: RegEx, head_re: RegEx, bullet_re: RegEx) -> String:
	var line := raw_line.strip_edges()
	if line == "":
		return ""
	if line.begins_with("---") or line.begins_with("***"):
		return _HR_LINE
	var head := head_re.search(line)
	if head != null:
		var level := head.get_string(1).length()
		var title := _inline(head.get_string(2), bold_re, code_re)
		if level <= 2:
			return "[b][font_size=20]%s[/font_size][/b]" % title
		return "[b]%s[/b]" % title
	var bullet := bullet_re.search(raw_line.strip_edges(false, true))
	if bullet != null:
		return "%s%s %s" % [bullet.get_string(1), _BULLET, _inline(bullet.get_string(2), bold_re, code_re)]
	return _inline(line, bold_re, code_re)

static func _inline(text: String, bold_re: RegEx, code_re: RegEx) -> String:
	var out := bold_re.sub(text, "[b]$1[/b]", true)
	return code_re.sub(out, "[code]$1[/code]", true)
