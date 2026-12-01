(() => {
  const e = React.createElement;
  const { useState, useEffect } = React;

  const PRESET_PROMPTS = [
    {
      label: "Doctors' Conference",
      prompt:
        "I need a registration form for a doctors' conference with Name, Medical License Number, and Dietary Restrictions",
    },
    {
      label: "Fintech Conference",
      prompt:
        "I need a registration form for a Fintech conference with Name, Mobile number, and their business pain points",
    },
    {
      label: "SaaS Webinar",
      prompt:
        "Create a webinar signup form with Full Name, Work Email, Company Size dropdown, Role, and Consent checkbox",
    },
  ];

  function buildInitialValues(schema) {
    const init = {};
    if (!schema || !Array.isArray(schema.fields)) return init;
    for (const f of schema.fields) {
      if (f.type === "checkbox") {
        init[f.name] = f.options && f.options.length > 0 ? [] : false;
      } else {
        init[f.name] = "";
      }
    }
    return init;
  }

  function formatValue(val) {
    if (Array.isArray(val)) return val.length ? val.join(", ") : "(none selected)";
    if (typeof val === "boolean") return val ? "Yes (Checked)" : "No (Unchecked)";
    if (val === "" || val === null || val === undefined) return "(empty)";
    return String(val);
  }

  function TagPill({ text, tone = "slate", score = null }) {
    const tones = {
      slate: "bg-slate-100 text-slate-700 border-slate-200",
      indigo: "bg-indigo-50 text-indigo-700 border-indigo-200",
      emerald: "bg-emerald-50 text-emerald-700 border-emerald-200",
      violet: "bg-violet-50 text-violet-700 border-violet-200",
      amber: "bg-amber-50 text-amber-800 border-amber-200",
    };
    return e(
      "span",
      {
        className: `inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${tones[tone] || tones.slate}`,
      },
      e("span", null, `#${text}`),
      score !== null &&
        score !== undefined &&
        e(
          "span",
          {
            className: "rounded-full bg-white/80 px-1.5 py-0.2 text-[10px] font-semibold tabular-nums",
            title: "Cosine similarity score (all-MiniLM-L6-v2)",
          },
          Number(score).toFixed(2)
        )
    );
  }

  function DynamicField({ field, value, error, onChange }) {
    const baseInput =
      "w-full rounded-lg border px-3.5 py-2.5 text-sm text-slate-900 shadow-sm transition focus:outline-none focus:ring-2 " +
      (error
        ? "border-rose-400 focus:border-rose-500 focus:ring-rose-200 bg-rose-50/30"
        : "border-slate-300 focus:border-indigo-500 focus:ring-indigo-200 bg-white");

    const labelEl = e(
      "label",
      {
        htmlFor: `field-${field.name}`,
        className: "mb-1.5 flex items-center justify-between gap-2 text-sm font-medium text-slate-800",
      },
      e(
        "span",
        null,
        field.label,
        field.required && e("span", { className: "ml-1 text-rose-500" }, "*")
      ),
      e(
        "span",
        { className: "flex items-center gap-1.5 text-[11px] font-normal text-slate-400" },
        field.extract_value_topics &&
          e(
            "span",
            {
              className: "rounded bg-violet-50 px-1.5 py-0.5 font-medium text-violet-700",
              title: "Semantic value-level topic tagging enabled (all-MiniLM-L6-v2)",
            },
            "AI Topic Match"
          ),
        e("span", null, field.category)
      )
    );

    let controlEl = null;

    if (field.type === "textarea") {
      controlEl = e("textarea", {
        id: `field-${field.name}`,
        name: field.name,
        rows: 3,
        value: value ?? "",
        placeholder: field.placeholder || "",
        onChange: (ev) => onChange(field.name, ev.target.value),
        className: baseInput,
      });
    } else if (field.type === "select") {
      controlEl = e(
        "select",
        {
          id: `field-${field.name}`,
          name: field.name,
          value: value ?? "",
          onChange: (ev) => onChange(field.name, ev.target.value),
          className: baseInput,
        },
        e("option", { value: "" }, field.placeholder || `Select ${field.label}...`),
        (field.options || []).map((opt) =>
          e("option", { key: opt, value: opt }, opt)
        )
      );
    } else if (field.type === "radio") {
      controlEl = e(
        "div",
        { className: "space-y-2 pt-1" },
        (field.options || []).map((opt) =>
          e(
            "label",
            {
              key: opt,
              className:
                "flex cursor-pointer items-center gap-2.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm hover:border-indigo-300",
            },
            e("input", {
              type: "radio",
              name: field.name,
              value: opt,
              checked: value === opt,
              onChange: () => onChange(field.name, opt),
              className: "h-4 w-4 text-indigo-600 focus:ring-indigo-500",
            }),
            e("span", null, opt)
          )
        )
      );
    } else if (field.type === "checkbox" && field.options && field.options.length > 0) {
      const selected = Array.isArray(value) ? value : [];
      const toggle = (opt) => {
        if (selected.includes(opt)) {
          onChange(
            field.name,
            selected.filter((x) => x !== opt)
          );
        } else {
          onChange(field.name, [...selected, opt]);
        }
      };
      controlEl = e(
        "div",
        { className: "space-y-2 pt-1" },
        field.options.map((opt) =>
          e(
            "label",
            {
              key: opt,
              className:
                "flex cursor-pointer items-center gap-2.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm hover:border-indigo-300",
            },
            e("input", {
              type: "checkbox",
              checked: selected.includes(opt),
              onChange: () => toggle(opt),
              className: "h-4 w-4 rounded text-indigo-600 focus:ring-indigo-500",
            }),
            e("span", null, opt)
          )
        )
      );
    } else if (field.type === "checkbox") {
      return e(
        "div",
        { className: "space-y-1.5" },
        e(
          "label",
          {
            className:
              "flex cursor-pointer items-start gap-2.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2.5 text-sm hover:border-indigo-300",
          },
          e("input", {
            id: `field-${field.name}`,
            type: "checkbox",
            checked: Boolean(value),
            onChange: (ev) => onChange(field.name, ev.target.checked),
            className: "mt-0.5 h-4 w-4 rounded text-indigo-600 focus:ring-indigo-500",
          }),
          e(
            "span",
            { className: "font-medium text-slate-800" },
            field.label,
            field.required && e("span", { className: "ml-1 text-rose-500" }, "*")
          )
        ),
        field.help_text && e("p", { className: "text-xs text-slate-500" }, field.help_text),
        error && e("p", { className: "text-xs font-medium text-rose-600" }, error)
      );
    } else {
      controlEl = e("input", {
        id: `field-${field.name}`,
        name: field.name,
        type: field.type,
        value: value ?? "",
        placeholder: field.placeholder || "",
        onChange: (ev) => onChange(field.name, ev.target.value),
        className: baseInput,
      });
    }

    return e(
      "div",
      { className: "space-y-1" },
      labelEl,
      controlEl,
      field.help_text && e("p", { className: "text-xs text-slate-500" }, field.help_text),
      error && e("p", { className: "text-xs font-medium text-rose-600" }, error)
    );
  }

  function SubmissionResultCard({ submission, activeForm, onCopy, copied }) {
    if (!submission) return null;
    const tagEntries = Object.entries(submission.tag_map || {});
    const semanticFields = new Set(
      ((activeForm && activeForm.fields) || [])
        .filter((f) => f.extract_value_topics)
        .map((f) => f.name)
    );

    return e(
      "div",
      { className: "rounded-2xl border border-emerald-200 bg-white p-6 shadow-sm space-y-5" },
      e(
        "div",
        { className: "flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4" },
        e(
          "div",
          null,
          e(
            "div",
            { className: "flex items-center gap-2" },
            e(
              "span",
              { className: "inline-flex h-6 w-6 items-center justify-center rounded-full bg-emerald-100 text-xs font-bold text-emerald-700" },
              "✓"
            ),
            e("h3", { className: "text-base font-semibold text-slate-900" }, "Submission Mapped to Keywords & Semantic Value Tags")
          ),
          e(
            "p",
            { className: "mt-0.5 text-xs text-slate-500" },
            `Submission ID: ${submission.submission_id}`
          )
        ),
        e(
          "button",
          {
            type: "button",
            onClick: () => onCopy(submission),
            className:
              "rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-100",
          },
          copied ? "Copied JSON!" : "Copy Mapped JSON"
        )
      ),
      e(
        "div",
        null,
        e("h4", { className: "mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-500" }, "Field Inputs, Schema Meta-Tags & Value Topics (Cosine Similarity)"),
        e(
          "div",
          { className: "divide-y divide-slate-100 rounded-xl border border-slate-200" },
          submission.mapped_fields.map((mf) => {
            const vTags = mf.value_tags || [];
            const isSemanticField = semanticFields.has(mf.field_name);
            return e(
              "div",
              { key: mf.field_name, className: "flex flex-col gap-2.5 p-3.5 sm:flex-row sm:items-start sm:justify-between" },
              e(
                "div",
                { className: "min-w-0" },
                e("p", { className: "text-xs font-medium text-slate-500" }, mf.label),
                e("p", { className: "mt-0.5 break-words text-sm font-semibold text-slate-900" }, formatValue(mf.value))
              ),
              e(
                "div",
                { className: "flex flex-col items-start gap-1.5 sm:items-end" },
                e(
                  "div",
                  { className: "flex flex-wrap gap-1.5" },
                  mf.meta_tags.map((tag) => e(TagPill, { key: `s-${tag}`, text: tag, tone: "indigo" }))
                ),
                vTags.length > 0
                  ? e(
                      "div",
                      { className: "flex flex-wrap gap-1.5" },
                      vTags.map((vt) =>
                        e(TagPill, {
                          key: `v-${vt.tag}`,
                          text: vt.tag,
                          score: vt.score,
                          tone: "violet",
                        })
                      )
                    )
                  : isSemanticField &&
                    e(
                      "span",
                      { className: "text-[11px] italic text-slate-400" },
                      "No value topic matched above similarity threshold"
                    )
              )
            );
          })
        )
      ),
      e(
        "div",
        null,
        e("h4", { className: "mb-2.5 text-xs font-semibold uppercase tracking-wider text-slate-500" }, "Meta-Tag Index (Tag → Submitted Values)"),
        tagEntries.length === 0
          ? e("p", { className: "text-xs text-slate-500" }, "No non-empty fields to index.")
          : e(
              "div",
              { className: "grid gap-2.5 sm:grid-cols-2" },
              tagEntries.map(([tag, items]) => {
                const hasSemantic = items.some((i) => i.source === "semantic");
                return e(
                  "div",
                  { key: tag, className: "rounded-xl border border-slate-200 bg-slate-50/70 p-3" },
                  e(
                    "div",
                    { className: "mb-1.5 flex items-center justify-between gap-2" },
                    e(TagPill, { text: tag, tone: hasSemantic ? "violet" : "emerald" }),
                    e(
                      "span",
                      { className: "text-[10px] uppercase tracking-wide text-slate-400" },
                      hasSemantic ? "semantic" : "schema"
                    )
                  ),
                  e(
                    "ul",
                    { className: "space-y-1 text-xs text-slate-700" },
                    items.map((item) =>
                      e(
                        "li",
                        { key: `${tag}-${item.field_name}` },
                        e("span", { className: "font-medium text-slate-900" }, `${item.label}: `),
                        formatValue(item.value),
                        item.score !== null &&
                          item.score !== undefined &&
                          e(
                            "span",
                            { className: "ml-1.5 font-semibold text-violet-700" },
                            `(sim ${Number(item.score).toFixed(2)})`
                          )
                      )
                    )
                  )
                );
              })
            )
      )
    );
  }

  function App() {
    const [healthInfo, setHealthInfo] = useState({
      model: "gemini-3.5-flash-lite",
      similarity_threshold: 0.35,
    });
    const [prompt, setPrompt] = useState(PRESET_PROMPTS[1].prompt);
    const [generating, setGenerating] = useState(false);
    const [genError, setGenError] = useState("");
    const [activeForm, setActiveForm] = useState(null);
    const [recentForms, setRecentForms] = useState([]);
    const [formValues, setFormValues] = useState({});
    const [fieldErrors, setFieldErrors] = useState({});
    const [submitError, setSubmitError] = useState("");
    const [submitting, setSubmitting] = useState(false);
    const [submissionResult, setSubmissionResult] = useState(null);
    const [submissions, setSubmissions] = useState([]);
    const [activeTab, setActiveTab] = useState("live");
    const [copied, setCopied] = useState(false);
    const [logsData, setLogsData] = useState({ log_file: "app.log", lines: [] });
    const [loadingLogs, setLoadingLogs] = useState(false);

    async function loadRecentForms() {
      try {
        const res = await fetch("/api/forms");
        if (res.ok) setRecentForms(await res.json());
      } catch (_) {}
    }

    async function loadSubmissions(formId) {
      try {
        const res = await fetch(`/api/forms/${formId}/submissions`);
        if (res.ok) setSubmissions(await res.json());
      } catch (_) {}
    }

    async function loadLogs() {
      setLoadingLogs(true);
      try {
        const res = await fetch("/api/logs?lines=100");
        if (res.ok) setLogsData(await res.json());
      } catch (_) {
      } finally {
        setLoadingLogs(false);
      }
    }

    useEffect(() => {
      fetch("/health")
        .then((r) => (r.ok ? r.json() : null))
        .then((d) => {
          if (d) setHealthInfo(d);
        })
        .catch(() => {});
      loadRecentForms();
      loadLogs();
    }, []);

    function selectForm(schema) {
      setActiveForm(schema);
      setFormValues(buildInitialValues(schema));
      setFieldErrors({});
      setSubmitError("");
      setSubmissionResult(null);
      setActiveTab("live");
      loadSubmissions(schema.form_id);
    }

    async function handleGenerate(ev) {
      if (ev) ev.preventDefault();
      if (!prompt.trim()) {
        setGenError("Please enter a prompt describing the form you need.");
        return;
      }
      setGenerating(true);
      setGenError("");
      try {
        const res = await fetch("/api/forms/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ prompt: prompt.trim() }),
        });
        const data = await res.json();
        if (!res.ok) {
          setGenError(data.detail || "Failed to generate form.");
          return;
        }
        selectForm(data);
        loadRecentForms();
        loadLogs();
      } catch (err) {
        setGenError(`Network error: ${err.message}`);
      } finally {
        setGenerating(false);
      }
    }

    async function handleOpenRecent(formId) {
      setGenError("");
      try {
        const res = await fetch(`/api/forms/${formId}`);
        if (res.ok) {
          const schema = await res.json();
          setPrompt(schema.prompt);
          selectForm(schema);
        }
      } catch (_) {}
    }

    function handleFieldChange(name, val) {
      setFormValues((prev) => ({ ...prev, [name]: val }));
      setFieldErrors((prev) => {
        if (!prev[name]) return prev;
        const next = { ...prev };
        delete next[name];
        return next;
      });
    }

    async function handleSubmitForm(ev) {
      ev.preventDefault();
      if (!activeForm) return;
      setSubmitting(true);
      setSubmitError("");
      setFieldErrors({});
      try {
        const res = await fetch(`/api/forms/${activeForm.form_id}/submit`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ values: formValues }),
        });
        const data = await res.json();
        if (res.status === 422 && data.field_errors) {
          setFieldErrors(data.field_errors);
          setSubmitError(data.detail || "Please check the required fields.");
          loadLogs();
          return;
        }
        if (!res.ok) {
          setSubmitError(data.detail || "Submission failed.");
          loadLogs();
          return;
        }
        setSubmissionResult(data);
        setSubmissions((prev) => [data, ...prev]);
        loadLogs();
      } catch (err) {
        setSubmitError(`Network error: ${err.message}`);
      } finally {
        setSubmitting(false);
      }
    }

    function handleCopyJson(payload) {
      navigator.clipboard.writeText(JSON.stringify(payload, null, 2));
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    }

    return e(
      "div",
      { className: "min-h-screen flex flex-col" },
      e(
        "header",
        { className: "sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur" },
        e(
          "div",
          { className: "mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-3.5 sm:px-6" },
          e(
            "div",
            { className: "flex items-center gap-2.5" },
            e(
              "div",
              { className: "flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-600 text-sm font-bold text-white shadow-sm" },
              "UI"
            ),
            e(
              "div",
              null,
              e("h1", { className: "text-base font-bold text-slate-900" }, "Dynamic Form Generator"),
              e("p", { className: "text-xs text-slate-500" }, "Generative UI · Safe JSON Schema · MiniLM Value-Level Tagging")
            )
          ),
          e(
            "div",
            { className: "flex flex-wrap items-center gap-2" },
            e(
              "span",
              { className: "rounded-full border border-indigo-200 bg-indigo-50 px-3 py-1 text-xs font-medium text-indigo-700" },
              `LLM: ${healthInfo.model}`
            ),
            e(
              "span",
              { className: "rounded-full border border-violet-200 bg-violet-50 px-3 py-1 text-xs font-medium text-violet-700" },
              `MiniLM ≥ ${Number(healthInfo.similarity_threshold ?? 0.35).toFixed(2)}`
            )
          )
        )
      ),

      e(
        "main",
        { className: "mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6 space-y-8" },
        e(
          "section",
          { className: "rounded-2xl border border-slate-200 bg-white p-6 shadow-sm" },
          e(
            "div",
            { className: "mb-4" },
            e("h2", { className: "text-xl font-bold text-slate-900" }, "Describe the form you need"),
            e(
              "p",
              { className: "mt-1 text-sm text-slate-600" },
              "Gemini builds a validated JSON schema with candidate topics, renders a live landing form safely, and all-MiniLM-L6-v2 maps submitted answers to canonical tags with similarity scores."
            )
          ),
          e(
            "form",
            { onSubmit: handleGenerate, className: "space-y-4" },
            e("textarea", {
              rows: 3,
              value: prompt,
              onChange: (ev) => setPrompt(ev.target.value),
              placeholder:
                "e.g., I need a registration form for a Fintech conference with Name, Mobile number, and their business pain points",
              className:
                "w-full rounded-xl border border-slate-300 bg-slate-50/50 px-4 py-3 text-sm text-slate-900 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-200",
            }),
            e(
              "div",
              { className: "flex flex-wrap items-center justify-between gap-3" },
              e(
                "div",
                { className: "flex flex-wrap items-center gap-2" },
                e("span", { className: "text-xs font-medium text-slate-500" }, "Try example:"),
                PRESET_PROMPTS.map((preset) =>
                  e(
                    "button",
                    {
                      key: preset.label,
                      type: "button",
                      onClick: () => setPrompt(preset.prompt),
                      className:
                        "rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 transition hover:border-indigo-300 hover:bg-indigo-50 hover:text-indigo-700",
                    },
                    preset.label
                  )
                )
              ),
              e(
                "button",
                {
                  type: "submit",
                  disabled: generating,
                  className:
                    "inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60",
                },
                generating ? "Generating Form..." : "Generate Live Form"
              )
            )
          ),
          genError &&
            e(
              "div",
              { className: "mt-4 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700" },
              genError
            )
        ),

        e(
          "div",
          { className: "grid gap-6 lg:grid-cols-12" },
          e(
            "div",
            { className: "lg:col-span-8 space-y-6" },
            e(
              "div",
              { className: "rounded-2xl border border-slate-200 bg-white shadow-sm overflow-hidden" },
              e(
                "div",
                { className: "flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-5 py-3" },
                e(
                  "div",
                  { className: "flex flex-wrap gap-1.5" },
                  [
                    ["live", "Landing Screen Form"],
                    ["schema", "JSON Schema & Topics"],
                    ["submissions", `Submissions (${submissions.length})`],
                    ["logs", `Monitor Logs (${logsData.log_file})`],
                  ].map(([id, text]) =>
                    e(
                      "button",
                      {
                        key: id,
                        type: "button",
                        onClick: () => {
                          setActiveTab(id);
                          if (id === "logs") loadLogs();
                        },
                        className:
                          "rounded-lg px-3 py-1.5 text-xs font-semibold transition " +
                          (activeTab === id
                            ? "bg-white text-indigo-700 shadow-sm border border-slate-200"
                            : "text-slate-600 hover:text-slate-900"),
                      },
                      text
                    )
                  )
                ),
                activeForm &&
                  e("span", { className: "text-[11px] text-slate-400" }, `Form ID: ${activeForm.form_id}`)
              ),

              activeTab === "logs"
                ? e(
                    "div",
                    { className: "p-6 space-y-3" },
                    e(
                      "div",
                      { className: "flex items-center justify-between" },
                      e(
                        "p",
                        { className: "text-xs text-slate-600" },
                        `Live tail of ${logsData.log_file} (stored in your repo root).`
                      ),
                      e(
                        "button",
                        {
                          type: "button",
                          onClick: loadLogs,
                          disabled: loadingLogs,
                          className:
                            "rounded-lg border border-slate-200 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100",
                        },
                        loadingLogs ? "Refreshing..." : "Refresh Logs"
                      )
                    ),
                    e(
                      "pre",
                      { className: "max-h-[460px] overflow-auto rounded-xl bg-slate-900 p-4 text-[11px] leading-relaxed text-emerald-300" },
                      (logsData.lines && logsData.lines.length > 0)
                        ? logsData.lines.join("\n")
                        : "No log lines recorded yet."
                    )
                  )
                : !activeForm
                ? e(
                    "div",
                    { className: "p-12 text-center" },
                    e("p", { className: "text-base font-semibold text-slate-700" }, "Your generated landing form will appear here"),
                    e(
                      "p",
                      { className: "mt-1 text-sm text-slate-500" },
                      "Pick an example prompt above or write your own, then click Generate Live Form."
                    )
                  )
                : activeTab === "live"
                ? e(
                    "div",
                    { className: "p-6 sm:p-8" },
                    e(
                      "div",
                      { className: "mb-6 border-b border-slate-100 pb-5" },
                      e(
                        "div",
                        { className: "mb-2.5 flex flex-wrap gap-1.5" },
                        (activeForm.domain_tags || []).map((tag) =>
                          e(TagPill, { key: tag, text: tag, tone: "amber" })
                        )
                      ),
                      e("h3", { className: "text-2xl font-bold text-slate-900" }, activeForm.title),
                      activeForm.subtitle &&
                        e("p", { className: "mt-1.5 text-sm text-slate-600" }, activeForm.subtitle)
                    ),
                    e(
                      "form",
                      { onSubmit: handleSubmitForm, className: "space-y-4" },
                      activeForm.fields.map((field) =>
                        e(DynamicField, {
                          key: field.name,
                          field,
                          value: formValues[field.name],
                          error: fieldErrors[field.name],
                          onChange: handleFieldChange,
                        })
                      ),
                      submitError &&
                        e(
                          "div",
                          { className: "rounded-xl border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-700" },
                          submitError
                        ),
                      e(
                        "div",
                        { className: "pt-2" },
                        e(
                          "button",
                          {
                            type: "submit",
                            disabled: submitting,
                            className:
                              "w-full rounded-xl bg-slate-900 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-800 disabled:opacity-60",
                          },
                          submitting ? "Mapping & Tagging..." : activeForm.submit_label || "Submit"
                        )
                      )
                    )
                  )
                : activeTab === "schema"
                ? e(
                    "div",
                    { className: "p-6 space-y-4" },
                    e(
                      "p",
                      { className: "text-xs text-slate-600" },
                      "Validated via Pydantic whitelist before deterministic React rendering; candidate_topics are embedded locally by all-MiniLM-L6-v2 on submission."
                    ),
                    e(
                      "pre",
                      { className: "max-h-[480px] overflow-auto rounded-xl bg-slate-900 p-4 text-xs text-slate-100" },
                      JSON.stringify(activeForm, null, 2)
                    )
                  )
                : e(
                    "div",
                    { className: "p-6 space-y-4" },
                    submissions.length === 0
                      ? e("p", { className: "text-sm text-slate-500" }, "No submissions recorded for this form yet.")
                      : submissions.map((sub) =>
                          e(SubmissionResultCard, {
                            key: sub.submission_id,
                            submission: sub,
                            activeForm,
                            onCopy: handleCopyJson,
                            copied,
                          })
                        )
                  )
            ),

            activeTab === "live" &&
              e(SubmissionResultCard, {
                submission: submissionResult,
                activeForm,
                onCopy: handleCopyJson,
                copied,
              })
          ),

          e(
            "aside",
            { className: "lg:col-span-4" },
            e(
              "div",
              { className: "rounded-2xl border border-slate-200 bg-white p-5 shadow-sm" },
              e("h3", { className: "text-sm font-semibold text-slate-900" }, "Recent Generated Forms"),
              e(
                "p",
                { className: "mt-0.5 text-xs text-slate-500" },
                "Saved in SQLite — click any form to reload and submit."
              ),
              recentForms.length === 0
                ? e("p", { className: "mt-4 text-xs text-slate-400" }, "No forms generated yet.")
                : e(
                    "div",
                    { className: "mt-4 space-y-2.5" },
                    recentForms.map((item) =>
                      e(
                        "button",
                        {
                          key: item.form_id,
                          type: "button",
                          onClick: () => handleOpenRecent(item.form_id),
                          className:
                            "w-full rounded-xl border p-3 text-left transition " +
                            (activeForm && activeForm.form_id === item.form_id
                              ? "border-indigo-400 bg-indigo-50/60"
                              : "border-slate-200 hover:border-slate-300 hover:bg-slate-50"),
                        },
                        e("p", { className: "text-sm font-semibold text-slate-900 line-clamp-1" }, item.title),
                        e("p", { className: "mt-0.5 text-xs text-slate-500 line-clamp-2" }, item.prompt),
                        e(
                          "div",
                          { className: "mt-2 flex items-center justify-between text-[11px] text-slate-400" },
                          e("span", null, `${item.field_count} fields`),
                          e("span", null, item.form_id)
                        )
                      )
                    )
                  )
            )
          )
        )
      )
    );
  }

  ReactDOM.createRoot(document.getElementById("root")).render(e(App));
})();
