-- Pandoc Lua filter: keep only running prose for AI-detection.
-- Drops code blocks and chunks, inline code, citations, raw TeX/HTML, and math,
-- so that R chunks, \citep{} keys and macros do not reach the detector.
function Header(el) return {} end
function CodeBlock(el) return {} end
function Code(el) return {} end
function Cite(el) return {} end
function RawBlock(el) return {} end
function RawInline(el) return {} end
function Math(el) return pandoc.Str("[math]") end
function Image(el) return {} end
function Table(el) return {} end
function Figure(el) return {} end
