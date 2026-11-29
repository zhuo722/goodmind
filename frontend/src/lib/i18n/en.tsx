import type { ReactNode } from "react";

/**
 * English copy — the source of truth for the message shape.
 * `zh.tsx` must satisfy `Messages`, so a missing translation fails the type check.
 */
export const en = {
  locale: "en" as const,
  dateLocale: "en-SG",
  languageName: "English",

  common: {
    signOut: "Sign out",
    unknownError: "Unknown error",
    close: "Close",
    loading: "Loading",
    language: "Language",
  },

  status: {
    serviceOnline: "Service online",
    serviceOffline: "Service offline",
    service: (status: string) => `Service ${status}`,
    connecting: "Connecting",
    loadingModel: "Loading model",
    mockModel: "Mock demo model",
    modelUnknown: "Model status unknown",
  },

  notice: {
    clinical: "GoodMind is not a diagnostic or clinical service.",
    portfolio: "GoodMind is a portfolio project set in an NTU scenario. It is not an official NTU service, and is not affiliated with or endorsed by NTU.",
  },

  signIn: {
    checking: "Checking your details…",
    studentOnly: "This sign-in is for students. This account can't be used here.",
    noWorkspace: "This account doesn't have access to the workspace.",
    welcome: "Welcome back. Taking you in…",
    wrong: "Incorrect username or password",
    tooMany: "Too many attempts. Please wait a few minutes and try again.",
    demoFilled: "Local demo: the demo account is filled in for you.",
  },

  login: {
    kicker: "A quiet place to think out loud",
    line1: "Say it out loud.",
    line2Before: "Feel a little ",
    highlight: "lighter",
    line2After: ".",
    lede: "GoodMind is a companion that's there whenever you need to talk — about stress, sleepless nights or the knots in your relationships. And when you need more than a conversation, it helps you reach real people.",
    cardTitle: "What's on your mind?",
    cardNote: "Sign in and start talking. No forms to fill in.",
    username: "Username",
    usernameRequired: "Enter your username",
    password: "Password",
    passwordRequired: "Enter your password",
    submit: "Start a conversation",
    or: "or",
    guest: "Continue without signing in",
    guestNote: "You'll get a private, temporary space. Please don't share details that identify you.",
    crisis: (b: (text: string) => ReactNode): ReactNode => (
      <>In immediate danger? Call {b("995")}, or reach SOS on {b("1767")} or mindline on {b("1771")}, any time of day.</>
    ),
    principles: [
      ["Listens without judging", "You don't need the right words. Start with the truest one."],
      ["Private, with clear limits", "Conversations are only used for support and safety care."],
      ["Real people, when it matters", "If your safety is at risk, NTU's care team is quietly alerted."],
    ] as [string, string][],
  },

  staff: {
    title: "Care Team workspace",
    note: "For authorised NTU counselling and student care staff. Review risk signals, case progress and agent run traces.",
    account: "Staff account",
    accountRequired: "Enter your staff account",
    password: "Password",
    passwordRequired: "Enter your password",
    submit: "Sign in",
  },

  student: {
    newConversation: "New conversation",
    newChatConfirm: "Start a new conversation?",
    newChatConfirmBody: "This conversation will be cleared from the page.",
    newChatOk: "Start fresh",
    newChatCancel: "Not yet",
    weatherTitle: "How's the weather inside?",
    breatheTitle: "Breathe for a minute",
    breatheNote: "Slow your body down",
    helpTitle: "Need to talk to someone now?",
    openMenu: "Open menu",
    turns: (n: number) => `This conversation · ${n} ${n === 1 ? "turn" : "turns"}`,
    privacy: "Private to you",
    disclaimer: "GoodMind can make mistakes and isn't a substitute for professional help. If you're in danger, call 995 or SOS at 1767.",
    greeting: (hour: number): string => {
      if (hour < 0) return "Hello";
      if (hour < 5) return "It's late";
      if (hour < 12) return "Good morning";
      if (hour < 18) return "Good afternoon";
      return "Good evening";
    },
    greetingLine: (greeting: string, name: string | null) => `${greeting}${name ? `, ${name}` : ""}.`,
    prompt: "What's on your mind today?",
    startersLabel: "Or start with one of these",
    sendFailed: "That message didn't go through. Please try again in a moment.",
    youSaid: "You said:",
    gmReplied: "GoodMind replied:",
    thinking: "Thinking about how to respond…",
    stages: {
      reading: "Reading what you wrote…",
      reflecting: "Thinking it through carefully…",
      gathering: "Looking for things that might help…",
      composing: "Putting a reply together…",
    },
    composerLabel: "Write what's on your mind",
    placeholder: "Take your time. It doesn't have to come out perfectly.",
    placeholderDocked: "Keep going…",
    composerHint: "Enter to send · Shift + Enter for a new line",
    send: "Send",
    replyFailed: "I couldn't put together a reply this time. Could you say that again?",
    notSent: (detail: string) => `Message not sent: ${detail}`,
    slowDown: "You're sending messages faster than I can keep up with. Take a breath and try again in a minute.",
    starters: [
      { title: "I can't sleep", note: "My mind won't switch off at night", text: "I've been really stressed lately and I can't fall asleep at night." },
      { title: "Exams are getting to me", note: "Anxious, can't settle down", text: "I'm so anxious about my exams that I can't calm down." },
      { title: "Feeling lonely", note: "Low energy, don't feel like talking", text: "I've been feeling low lately and I don't really want to talk to anyone." },
      { title: "Things are tense at home", note: "Family, friends or relationships", text: "I'd like to talk about some conflict I've been having with my family." },
    ],
    weathers: {
      clear: { label: "Clear", line: "I'm feeling fairly bright today and wanted to share something." },
      partly: { label: "Cloudy", line: "Today feels partly cloudy — some good, some not, hard to say." },
      overcast: { label: "Grey", line: "Today feels grey and heavy. I can't get going." },
      drizzle: { label: "Drizzle", line: "There's a light drizzle in my head today. I feel a bit sad." },
      storm: { label: "Storm", line: "It feels stormy inside today. Everything is a mess and it hurts." },
    },
    helplines: {
      mindline: { name: "National mindline", note: "24/7 · WhatsApp 6669 1771" },
      sos: { name: "Samaritans of Singapore", note: "24/7 · if you're thinking of suicide" },
      ucc: { name: "NTU Counselling Centre", note: "Office hours" },
      emergency: { name: "Emergency", note: "If you're in immediate danger" },
    },
  },

  breathing: {
    in: "Breathe in",
    hold: "Hold",
    out: "Breathe out slowly",
    dialog: "One-minute breathing exercise",
    end: "End exercise",
    done: "Nicely done. Stop whenever you like, or keep going.",
    guide: "Follow the circle. No need to force it — just notice the air moving in and out.",
    round: (n: number) => `Round ${n} · 4 — 4 — 6`,
  },

  admin: {
    nav: {
      overview: "Today",
      reports: "Reports",
      cases: "Cases",
      traces: "Agent traces",
      delivery: "Ledger",
      knowledge: "Knowledge",
    },
    titles: {
      overview: "Today",
      reports: "Reports",
      cases: "Cases",
      traces: "Agent traces",
      delivery: "Risk ledger",
      knowledge: "Knowledge base",
    },
    workspace: "Care Team workspace",
    staffFallback: "Staff",
    refreshFailed: "Refresh failed",
    updated: (time: string) => `Updated ${time}`,
    loadFailed: (error: string) => `Couldn't load data: ${error}`,

    headline: {
      openHigh: (n: number): ReactNode => (
        <><em>{n}</em> {n === 1 ? "student" : "students"} with a high-risk signal<br />{n === 1 ? "is" : "are"} still waiting for follow-up.</>
      ),
      open: (n: number): ReactNode => <>{n} open {n === 1 ? "case" : "cases"} to follow up.<br />No unhandled high-risk signals.</>,
      steady: (): ReactNode => <>All steady.<br />Every case has someone on it.</>,
      empty: (): ReactNode => <>No reports yet.<br />This lights up once students start talking.</>,
    },
    metrics: {
      reports: "Reports",
      reportsMeta: (n: number) => `+${n} today`,
      high: "High risk",
      highMeta: (pct: number) => `${pct}% of all`,
      open: "Open cases",
      openMeta: (n: number) => `of ${n}`,
      ledger: "Ledger writes",
      ledgerMeta: (n: number) => `${n} ok`,
    },
    overview: {
      trend: "Reports, last 7 days",
      trendMeta: (n: number) => `${n} total`,
      highRisk: "high risk",
      trendAria: "Reports over the last seven days",
      trendTip: (date: string, count: number, high: number) => `${date}: ${count} reports, ${high} high risk`,
      riskMix: "Risk mix",
      emotion: "Emotion",
      intent: "Intent",
      attention: "Needs attention",
      allReports: "All reports",
      quiet: "No medium or high-risk reports. Keep an eye out.",
    },
    reports: {
      all: "All",
      filterAria: "Filter by risk",
      search: "Search students or summaries",
      tableAria: "Reports",
      student: "Student",
      summary: "Summary",
      emotionIntent: "Emotion / intent",
      confidence: "Conf.",
      risk: "Risk",
      unknownStudent: "Unknown student",
      noMatch: "No reports match.",
      none: "No reports yet.",
    },
    cases: {
      none: "No cases yet. High-risk conversations open a case here automatically.",
      caseNo: (id: number) => `Case #${id}`,
      notFollowed: "Not followed up",
      empty: "Nothing here",
    },
    traces: {
      title: (user: string | null) => `A conversation with ${user || "an anonymous student"}`,
      anonymous: "Anonymous",
      input: "Input",
      redacted: "Redacted",
      collaboration: "Agent collaboration",
      steps: (n: number) => `${n} steps`,
      meta: (events: number, tasks: number, artifacts: number) => `${events} events · ${tasks} tasks · ${artifacts} artifacts`,
      knowledge: "Retrieved knowledge",
      showMore: (chars: number) => `Show all (${chars} characters)`,
      showLess: "Show less",
      error: (e: string) => `Couldn't load agent traces: ${e}`,
      loading: "Loading agent traces…",
      none: "No agent runs yet.",
    },
    delivery: {
      delivered: (ok: number, total: number) => `${ok}/${total} written`,
      report: (id: number) => `Report #${id}`,
      none: "Nothing yet",
      ledgerTitle: "Excel ledger",
      ledgerNote: "Each report written to the risk ledger",
    },
    knowledge: {
      intro: "PDF, Markdown or TXT. Files are chunked and added to hybrid search automatically.",
      chooseFile: "Choose a file first.",
      parsing: "Parsing, chunking and indexing…",
      added: (source: string, chunks: number) => `Added “${source}” as ${chunks} chunks.`,
      uploadFailed: (e: string) => `Upload failed: ${e}`,
      backingUp: "Backing up the vector index…",
      rebuilding: "Rebuilding the vector index…",
      backedUp: (snapshot: string) => `Backup saved: ${snapshot}`,
      rebuilt: (n: number) => `Rebuilt: ${n} chunks indexed.`,
      failed: (e: string) => `That didn't work: ${e}`,
      stored: "Stored chunks",
      vector: "Vector chunks",
      vectorSearch: "Vector search",
      byLanguage: "Chinese / English",
      unknown: "Unknown",
      on: "On",
      off: "Off",
      statusFailed: (e: string) => `Couldn't read status: ${e}`,
      dropTitle: "Drop a document here",
      dropNote: "or click to browse · one file at a time · wellbeing guides, campus resources, crisis protocols",
      upload: "Upload",
      rebuild: "Rebuild vector index",
      backup: "Back up index",
    },
    drawer: {
      loading: "Loading the full conversation…",
      loadFailed: (e: string) => `Couldn't load the conversation: ${e}`,
      empty: "No messages in this conversation yet.",
      risk: "Risk",
      emotion: "Emotion",
      intent: "Intent",
      confidence: "Confidence",
      report: (id: number, time: string) => `Report #${id} · ${time}`,
      assessment: "Assessment summary",
      transcript: "Full conversation",
      status: "Status",
      followedUpBy: "Followed up by",
      notYet: "Not yet",
      caseOpened: (id: number, time: string) => `Case #${id} · opened ${time}`,
      reportFallback: (id: number) => `Report #${id}`,
      caseSummary: "Case summary",
      handoff: "Handoff notes",
      notes: "Follow-up log",
      notesLoading: "Loading…",
      notesEmpty: "No follow-up notes yet.",
      followUpLabel: "Log a follow-up",
      followUpPlaceholder: "e.g. Called the student, safe for now, UCC appointment booked.",
      followUpSubmit: "Log follow-up",
      followUpFirstHint: "Your first note marks the case as followed up, with you as the staff member.",
      followUpFailed: (e: string) => `Not saved: ${e}`,
      openSource: "Open the source report and full conversation",
    },
    labels: {
      risk: { HIGH: "High", MEDIUM: "Medium", LOW: "Low" },
      emotion: { NORMAL: "Steady", ANXIETY: "Anxious", DEPRESSED: "Low mood", HIGH_RISK: "Crisis" },
      intent: { CHAT: "Chat", CONSULT: "Support", RISK: "Intervention" },
      caseStatus: { OPEN: "Open", ACKNOWLEDGED: "Followed up" },
      toolStatus: { SUCCESS: "Done", FAILED: "Failed", PENDING: "Queued", RUNNING: "Running" },
      role: { USER: "Student", ASSISTANT: "GoodMind", SYSTEM: "System" } as Record<string, string>,
      unknown: "Unknown",
      justNow: "just now",
      minutesAgo: (n: number) => `${n} min ago`,
      hoursAgo: (n: number) => `${n} h ago`,
      daysAgo: (n: number) => `${n} d ago`,
    },
  },
};

// Strings widen so translations can differ; functions keep their signatures (annotate literal returns as string).
// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Widen<T> = T extends (...args: any[]) => any
  ? T
  : T extends string
    ? string
    : T extends readonly (infer U)[]
      ? Widen<U>[]
      : T extends object
        ? { [K in keyof T]: Widen<T[K]> }
        : T;

export type Messages = Omit<Widen<typeof en>, "locale"> & { locale: "en" | "zh" };
