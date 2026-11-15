import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
  type RefObject,
} from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpLeft,
  AudioLines,
  BarChart3,
  Bell,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  Clock3,
  FileImage,
  FileText,
  Filter,
  Headphones,
  HelpCircle,
  Home,
  LayoutDashboard,
  MapPin,
  Menu,
  MessageSquareText,
  Mic,
  MoreHorizontal,
  Plus,
  Search,
  Send,
  Settings2,
  ShieldCheck,
  Sparkles,
  Tag,
  TrendingUp,
  UploadCloud,
  Waves,
  X,
  Zap,
} from "lucide-react";

type Screen = "overview" | "reports" | "analytics" | "lexicon";
type Sector =
  | "البنية التحتية والطرق"
  | "النظافة والبيئة"
  | "الحرارة والتشجير"
  | "الإنارة والمرافق";
type Priority = "عاجل" | "متوسط" | "اعتيادي";
type Status = "جديد" | "قيد المعالجة" | "مُنجز";
type Ticket = {
  id: string;
  text: string;
  district: string;
  sector: Sector;
  priority: Priority;
  status: Status;
  reporter: string;
  time: string;
  keywords: string[];
  formalText: string;
};

const districts = [
  "شارع الجامعة",
  "الجبيهة",
  "طبربور",
  "وسط البلد",
  "صويلح",
  "الدوار السابع",
  "عبدون",
  "ماركا",
  "تلاع العلي",
];
const sectors: Sector[] = [
  "البنية التحتية والطرق",
  "النظافة والبيئة",
  "الحرارة والتشجير",
  "الإنارة والمرافق",
];
const sectorColors: Record<Sector, string> = {
  "البنية التحتية والطرق": "#cf8654",
  "النظافة والبيئة": "#5d9b83",
  "الحرارة والتشجير": "#80a96d",
  "الإنارة والمرافق": "#7d91b6",
};
const priorityClass: Record<Priority, string> = {
  عاجل: "urgent",
  متوسط: "medium",
  اعتيادي: "normal",
};
const statusCycle: Status[] = ["جديد", "قيد المعالجة", "مُنجز"];
const seedTickets: Ticket[] = [
  {
    id: "AMM-409",
    text: "في جورة كبيرة بشارع الجامعة بتكسر السيارات، صارلها فترة وما حدا صلحها",
    district: "شارع الجامعة",
    sector: "البنية التحتية والطرق",
    priority: "عاجل",
    status: "جديد",
    reporter: "مواطن",
    time: "منذ 12 دقيقة",
    keywords: ["جورة", "بتكسر السيارات"],
    formalText: "حفرة عميقة في الطريق تشكل خطراً على المركبات",
  },
  {
    id: "AMM-408",
    text: "الحاويات فل عند دوار الجبيهة وإلها يومين ما انلمّت",
    district: "الجبيهة",
    sector: "النظافة والبيئة",
    priority: "متوسط",
    status: "قيد المعالجة",
    reporter: "سارة م.",
    time: "منذ 38 دقيقة",
    keywords: ["الحاويات فل", "إلها يومين"],
    formalText: "امتلاء حاويات النفايات وتأخر جمعها",
  },
  {
    id: "AMM-407",
    text: "الإنارة طافية بالشارع الفرعي جنب المدرسة، والمنطقة عتمة بالليل",
    district: "طبربور",
    sector: "الإنارة والمرافق",
    priority: "متوسط",
    status: "قيد المعالجة",
    reporter: "مجهول",
    time: "منذ ساعة",
    keywords: ["الإنارة طافية", "عتمة"],
    formalText: "تعطل وحدات إنارة الشارع العام",
  },
  {
    id: "AMM-406",
    text: "الجو نار عند موقف الباصات وما في ولا شجرة أو مظلة",
    district: "صويلح",
    sector: "الحرارة والتشجير",
    priority: "متوسط",
    status: "جديد",
    reporter: "محمد ع.",
    time: "منذ ساعتين",
    keywords: ["الجو نار", "ما في ولا شجرة"],
    formalText: "نقص الظلال والغطاء الشجري في نقاط انتظار النقل العام",
  },
  {
    id: "AMM-405",
    text: "في هبوط بالشارع بعد الإشارة وبصير تجمع مي أول ما تشتي",
    district: "تلاع العلي",
    sector: "البنية التحتية والطرق",
    priority: "متوسط",
    status: "مُنجز",
    reporter: "ليان خ.",
    time: "منذ 3 ساعات",
    keywords: ["هبوط", "تجمع مي"],
    formalText: "هبوط في طبقة الطريق يسبب تجمع مياه الأمطار",
  },
  {
    id: "AMM-404",
    text: "الزبالة متراكمة جنب الحديقة من مبارح والريحة قوية",
    district: "عبدون",
    sector: "النظافة والبيئة",
    priority: "اعتيادي",
    status: "مُنجز",
    reporter: "مواطن",
    time: "منذ 4 ساعات",
    keywords: ["الزبالة متراكمة", "الريحة قوية"],
    formalText: "تراكم النفايات في محيط الحديقة العامة",
  },
  {
    id: "AMM-403",
    text: "غطاء المنهل مكسور عند مدخل ماركا وخطر على المارة",
    district: "ماركا",
    sector: "البنية التحتية والطرق",
    priority: "عاجل",
    status: "قيد المعالجة",
    reporter: "أحمد ن.",
    time: "منذ 5 ساعات",
    keywords: ["غطاء المنهل مكسور", "خطر"],
    formalText: "تلف غطاء منهول يشكل خطراً على السلامة العامة",
  },
  {
    id: "AMM-402",
    text: "رصيف المشاة مكسّر وفيه بلاط مفكوك بوسط البلد",
    district: "وسط البلد",
    sector: "الإنارة والمرافق",
    priority: "اعتيادي",
    status: "مُنجز",
    reporter: "نور س.",
    time: "أمس",
    keywords: ["مكسّر", "بلاط مفكوك"],
    formalText: "تضرر الرصيف وتفكك بلاط المشاة",
  },
];

const demoExamples = [
  "في جورة كبيرة بشارع الجامعة بتكسر السيارات، لازم تنحل فوراً",
  "الحاويات فل بالجبيهة وإلها يومين ما انلمّت",
  "الجو نار عند موقف الباصات بصويلح وما في شجر أو مظلات",
  "الإنارة طافية بطبربور والشارع عتمة بالليل",
];

const lexicon = [
  {
    phrase: "جورة",
    meaning: "حفرة في سطح الطريق",
    sector: "البنية التحتية والطرق",
    count: 24,
  },
  {
    phrase: "الحاويات فل",
    meaning: "امتلاء سعة حاويات النفايات",
    sector: "النظافة والبيئة",
    count: 19,
  },
  {
    phrase: "الإنارة طافية",
    meaning: "تعطل وحدات الإنارة العامة",
    sector: "الإنارة والمرافق",
    count: 16,
  },
  {
    phrase: "الجو نار",
    meaning: "ارتفاع الإجهاد الحراري",
    sector: "الحرارة والتشجير",
    count: 13,
  },
  {
    phrase: "مكسّر",
    meaning: "تضرر سطح الرصيف أو الطريق",
    sector: "البنية التحتية والطرق",
    count: 11,
  },
  {
    phrase: "الزبالة متراكمة",
    meaning: "تراكم النفايات في موقع عام",
    sector: "النظافة والبيئة",
    count: 9,
  },
  {
    phrase: "ما في ظل",
    meaning: "نقص الغطاء الشجري والمظلات",
    sector: "الحرارة والتشجير",
    count: 7,
  },
  {
    phrase: "عتمة",
    meaning: "ضعف أو انعدام الإضاءة العامة",
    sector: "الإنارة والمرافق",
    count: 6,
  },
];

const normalizeArabic = (value: string) =>
  value
    .replace(/[إأآ]/g, "ا")
    .replace(/ى/g, "ي")
    .replace(/ة/g, "ه")
    .replace(/[\u064B-\u065F\u0670]/g, "")
    .replace(/ـ/g, "")
    .toLowerCase();

function analyzeText(
  text: string,
  selectedDistrict = "استخراج تلقائي من النص",
) {
  const normalized = normalizeArabic(text);
  const locationMap: Record<string, string[]> = {
    "شارع الجامعة": ["شارع الجامعه", "الجامعة", "الجامعه"],
    الجبيهة: ["الجبيهه", "الجبيهة", "الجبيهه"],
    طبربور: ["طبربور"],
    "وسط البلد": ["وسط البلد"],
    صويلح: ["صويلح"],
    "الدوار السابع": ["الدوار السابع", "السابع"],
    عبدون: ["عبدون"],
    ماركا: ["ماركا"],
    "تلاع العلي": ["تلاع العلي"],
  };
  let district =
    selectedDistrict !== "استخراج تلقائي من النص"
      ? selectedDistrict
      : "لم يُحدّد بعد";
  if (selectedDistrict === "استخراج تلقائي من النص") {
    for (const [name, aliases] of Object.entries(locationMap)) {
      if (
        aliases.some((alias) => normalized.includes(normalizeArabic(alias)))
      ) {
        district = name;
        break;
      }
    }
  }
  const terms: Array<{ words: string[]; sector: Sector; formal: string }> = [
    {
      words: ["جوره", "حفره", "حفرة", "بتكسر", "هبوط", "منهل", "اسفلت"],
      sector: "البنية التحتية والطرق",
      formal: "مشكلة في سطح الطريق أو البنية التحتية",
    },
    {
      words: ["حاويات", "فل", "زباله", "نفايات", "ريحة", "انلمت"],
      sector: "النظافة والبيئة",
      formal: "تراكم النفايات أو امتلاء الحاويات",
    },
    {
      words: ["نار", "شجر", "ظل", "مظله", "حر", "حراره"],
      sector: "الحرارة والتشجير",
      formal: "نقص الظلال والغطاء الشجري أو الإجهاد الحراري",
    },
    {
      words: ["اناره", "طافيه", "عتمه", "رصيف", "بلاط", "لمبه"],
      sector: "الإنارة والمرافق",
      formal: "خلل في الإنارة أو المرافق العامة",
    },
  ];
  const matched = terms.find((term) =>
    term.words.some((word) => normalized.includes(normalizeArabic(word))),
  );
  const isUrgent = ["فورا", "خطير", "خطر", "بتكسر", "حادث", "مكسور"].some(
    (word) => normalized.includes(normalizeArabic(word)),
  );
  const priority: Priority = isUrgent ? "عاجل" : matched ? "متوسط" : "اعتيادي";
  const matchedPhrases = lexicon
    .filter((entry) => normalized.includes(normalizeArabic(entry.phrase)))
    .map((entry) => entry.phrase);
  const confidence =
    text.trim().length < 8
      ? 0
      : Math.min(
          96,
          68 +
            Math.min(text.trim().length, 90) * 0.24 +
            (district !== "لم يُحدّد بعد" ? 8 : 0) +
            (matched ? 7 : 0),
        );
  return {
    district,
    sector: matched?.sector ?? "غير محدد",
    formal:
      matched?.formal ??
      "لم يظهر تطابق واضح بعد؛ يحتاج البلاغ إلى مراجعة يدوية",
    priority,
    confidence: Math.round(confidence),
    phrases: matchedPhrases,
  };
}

function App() {
  const [screen, setScreen] = useState<Screen>("overview");
  const [tickets, setTickets] = useState<Ticket[]>(() => {
    try {
      const saved = localStorage.getItem("amman-pulse-tickets");
      return saved ? (JSON.parse(saved) as Ticket[]) : seedTickets;
    } catch {
      return seedTickets;
    }
  });
  const [complaint, setComplaint] = useState("");
  const [reporter, setReporter] = useState("");
  const [selectedDistrict, setSelectedDistrict] = useState(
    "استخراج تلقائي من النص",
  );
  const [filterSector, setFilterSector] = useState("الكل");
  const [filterStatus, setFilterStatus] = useState("الكل");
  const [searchQuery, setSearchQuery] = useState("");
  const [hotspotFilter, setHotspotFilter] = useState("الكل");
  const [toast, setToast] = useState("");
  const [photoName, setPhotoName] = useState("");
  const [isListening, setIsListening] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [showAllTickets, setShowAllTickets] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    try {
      localStorage.setItem("amman-pulse-tickets", JSON.stringify(tickets));
    } catch {
      /* التخزين المحلي اختياري في هذا النموذج */
    }
  }, [tickets]);
  useEffect(() => {
    if (!toast) return;
    const timer = window.setTimeout(() => setToast(""), 3200);
    return () => window.clearTimeout(timer);
  }, [toast]);

  const analysis = useMemo(
    () => analyzeText(complaint, selectedDistrict),
    [complaint, selectedDistrict],
  );
  const total = tickets.length;
  const urgentCount = tickets.filter(
    (ticket) => ticket.priority === "عاجل" && ticket.status !== "مُنجز",
  ).length;
  const resolvedCount = tickets.filter(
    (ticket) => ticket.status === "مُنجز",
  ).length;
  const completion = total ? Math.round((resolvedCount / total) * 100) : 0;
  const areaCounts = useMemo(
    () =>
      districts
        .map((district) => ({
          district,
          count: tickets.filter((ticket) => ticket.district === district)
            .length,
          urgent: tickets.filter(
            (ticket) =>
              ticket.district === district && ticket.priority === "عاجل",
          ).length,
        }))
        .sort((a, b) => b.count - a.count),
    [tickets],
  );
  const topAreas = areaCounts.slice(0, 4);
  const topArea = topAreas[0]?.district ?? "—";
  const sectorCounts = useMemo(
    () =>
      sectors.map((sector) => ({
        sector,
        count: tickets.filter((ticket) => ticket.sector === sector).length,
      })),
    [tickets],
  );
  const filteredTickets = useMemo(
    () =>
      tickets.filter((ticket) => {
        const matchesSearch =
          `${ticket.id} ${ticket.text} ${ticket.district} ${ticket.reporter}`
            .toLowerCase()
            .includes(searchQuery.toLowerCase());
        return (
          matchesSearch &&
          (filterSector === "الكل" || ticket.sector === filterSector) &&
          (filterStatus === "الكل" || ticket.status === filterStatus) &&
          (hotspotFilter === "الكل" || ticket.district === hotspotFilter)
        );
      }),
    [tickets, searchQuery, filterSector, filterStatus, hotspotFilter],
  );

  const navigate = (next: Screen) => {
    setScreen(next);
    setSidebarOpen(false);
    setHotspotFilter("الكل");
  };
  const submitTicket = () => {
    if (complaint.trim().length < 8) {
      setToast("اكتبي تفاصيل أكثر حتى نقدر نفهم البلاغ.");
      return;
    }
    const nextId = `AMM-${Math.max(409, ...tickets.map((ticket) => Number(ticket.id.split("-")[1]) || 0)) + 1}`;
    const newTicket: Ticket = {
      id: nextId,
      text: complaint.trim(),
      district:
        analysis.district === "لم يُحدّد بعد" ? "غير محدد" : analysis.district,
      sector: sectors.includes(analysis.sector as Sector)
        ? (analysis.sector as Sector)
        : "البنية التحتية والطرق",
      priority: analysis.priority,
      status: "جديد",
      reporter: reporter.trim() || "مواطن",
      time: "الآن",
      keywords: analysis.phrases.length
        ? analysis.phrases
        : complaint.trim().split(/\s+/).slice(0, 3),
      formalText: analysis.formal,
    };
    setTickets((current) => [newTicket, ...current]);
    setComplaint("");
    setReporter("");
    setSelectedDistrict("استخراج تلقائي من النص");
    setPhotoName("");
    setToast(`تم تسجيل البلاغ بنجاح · ${nextId}`);
    setScreen("reports");
    setSearchQuery("");
    setHotspotFilter("الكل");
  };
  const cycleStatus = (id: string) =>
    setTickets((current) =>
      current.map((ticket) => {
        if (ticket.id !== id) return ticket;
        const next =
          statusCycle[
            (statusCycle.indexOf(ticket.status) + 1) % statusCycle.length
          ];
        return { ...ticket, status: next };
      }),
    );
  const startVoiceInput = () => {
    const SpeechRecognition =
      (
        window as Window & {
          SpeechRecognition?: new () => SpeechRecognitionLike;
          webkitSpeechRecognition?: new () => SpeechRecognitionLike;
        }
      ).SpeechRecognition ??
      (
        window as Window & {
          webkitSpeechRecognition?: new () => SpeechRecognitionLike;
        }
      ).webkitSpeechRecognition;
    if (!SpeechRecognition) {
      setToast("الإدخال الصوتي غير مدعوم في هذا المتصفح. جرّبي Chrome.");
      return;
    }
    const recognition = new SpeechRecognition();
    recognition.lang = "ar-JO";
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    recognition.onresult = (event) => {
      setComplaint(
        (current) =>
          `${current}${current ? " " : ""}${event.results[0][0].transcript}`,
      );
      setIsListening(false);
    };
    recognition.onerror = () => {
      setIsListening(false);
      setToast("ما قدرنا نلتقط الصوت. تأكدي من صلاحية المايكروفون.");
    };
    recognition.onend = () => setIsListening(false);
    setIsListening(true);
    recognition.start();
  };
  const exportCsv = () => {
    const rows = [
      [
        "رقم البلاغ",
        "النص",
        "المنطقة",
        "القطاع",
        "الأولوية",
        "الحالة",
        "المبلّغ",
      ],
      ...tickets.map((ticket) => [
        ticket.id,
        ticket.text,
        ticket.district,
        ticket.sector,
        ticket.priority,
        ticket.status,
        ticket.reporter,
      ]),
    ];
    const csv =
      "\uFEFF" +
      rows
        .map((row) =>
          row.map((cell) => `"${String(cell).replace(/"/g, '""')}"`).join(","),
        )
        .join("\n");
    const link = document.createElement("a");
    link.href = URL.createObjectURL(
      new Blob([csv], { type: "text/csv;charset=utf-8;" }),
    );
    link.download = "amman-pulse-reports.csv";
    link.click();
    URL.revokeObjectURL(link.href);
    setToast("تم تجهيز ملف البلاغات بصيغة CSV.");
  };

  return (
    <div className="app-shell">
      <aside className={`sidebar ${sidebarOpen ? "sidebar-open" : ""}`}>
        <div className="brand-lockup">
          <div className="brand-mark">
            <Waves size={22} strokeWidth={2.2} />
          </div>
          <div>
            <div className="brand-name">نبض عمّان</div>
            <div className="brand-en">AMMAN PULSE</div>
          </div>
        </div>
        <div className="workspace-switch">
          <div className="workspace-icon">
            <LayoutDashboard size={16} />
          </div>
          <div className="workspace-copy">
            <b>مساحة العمل</b>
            <span>أمانة عمّان الكبرى</span>
          </div>
          <ChevronDown size={15} className="muted-icon" />
        </div>
        <div className="nav-label">القائمة الرئيسية</div>
        <nav className="main-nav">
          <NavButton
            active={screen === "overview"}
            icon={<Home size={18} />}
            label="نظرة عامة"
            onClick={() => navigate("overview")}
          />
          <NavButton
            active={screen === "reports"}
            icon={<MessageSquareText size={18} />}
            label="البلاغات الميدانية"
            count={tickets.length}
            onClick={() => navigate("reports")}
          />
          <NavButton
            active={screen === "analytics"}
            icon={<BarChart3 size={18} />}
            label="التحليلات والمؤشرات"
            onClick={() => navigate("analytics")}
          />
          <NavButton
            active={screen === "lexicon"}
            icon={<AudioLines size={18} />}
            label="قاموس اللهجة"
            onClick={() => navigate("lexicon")}
          />
        </nav>
        <div className="sidebar-divider" />
        <nav className="main-nav"></nav>
        <div className="sidebar-bottom">
          <div className="status-card">
            <div className="status-orb">
              <Activity size={16} />
            </div>
            <div>
              <b>النظام يعمل</b>
              <span>آخر تحديث قبل لحظات</span>
            </div>
            <span className="online-dot" />
          </div>
          <div className="profile-row">
            <div className="avatar">م</div>
            <div className="profile-copy">
              <b>مسؤول النظام</b>
              <span>فريق الرصد الحضري</span>
            </div>
            <MoreHorizontal size={19} className="muted-icon" />
          </div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-start">
            <button
              className="mobile-menu icon-button"
              onClick={() => setSidebarOpen((open) => !open)}
              aria-label="القائمة"
            >
              <Menu size={20} />
            </button>
            <div className="breadcrumb">
              <span>مساحة العمل</span>
              <ChevronLeft size={14} />
              <b>{screenTitle(screen)}</b>
            </div>
          </div>
          <div className="topbar-end">
            <div className="live-status">
              <span /> بيانات تجريبية مباشرة
            </div>
            <button
              className="icon-button notification-button"
              aria-label="الإشعارات"
              onClick={() => setToast("ما عندك إشعارات جديدة.")}
            >
              <Bell size={18} />
              <i />
            </button>
            <div className="top-date">الأحد، ١٥ نوفمبر ٢٠٢٦</div>
          </div>
        </header>

        {screen === "overview" && (
          <Overview
            tickets={tickets}
            total={total}
            urgentCount={urgentCount}
            topArea={topArea}
            completion={completion}
            areaCounts={areaCounts}
            sectorCounts={sectorCounts}
            onNavigate={navigate}
            onHotspot={(district) => {
              setHotspotFilter(district);
              setScreen("reports");
            }}
            onCycle={cycleStatus}
          />
        )}
        {screen === "reports" && (
          <ReportsPage
            tickets={filteredTickets}
            allCount={tickets.length}
            complaint={complaint}
            setComplaint={setComplaint}
            reporter={reporter}
            setReporter={setReporter}
            selectedDistrict={selectedDistrict}
            setSelectedDistrict={setSelectedDistrict}
            analysis={analysis}
            onSubmit={submitTicket}
            onCycle={cycleStatus}
            filterSector={filterSector}
            setFilterSector={setFilterSector}
            filterStatus={filterStatus}
            setFilterStatus={setFilterStatus}
            searchQuery={searchQuery}
            setSearchQuery={setSearchQuery}
            hotspotFilter={hotspotFilter}
            setHotspotFilter={setHotspotFilter}
            onTemplate={(value) => setComplaint(value)}
            onVoice={startVoiceInput}
            isListening={isListening}
            photoName={photoName}
            setPhotoName={setPhotoName}
            fileInputRef={fileInputRef}
            showAllTickets={showAllTickets}
            setShowAllTickets={setShowAllTickets}
          />
        )}
        {screen === "analytics" && (
          <AnalyticsPage
            tickets={tickets}
            areaCounts={areaCounts}
            sectorCounts={sectorCounts}
            completion={completion}
            onExport={exportCsv}
          />
        )}
        {screen === "lexicon" && <LexiconPage tickets={tickets} />}

        <footer className="page-footer">
          <span>© ٢٠٢٦ نبض عمّان</span>
          <span>
            <span className="footer-dot" /> منصة الرصد والتحليل الحضري
          </span>
          <span>صُمّم لخدمة مدينة أكثر استجابة</span>
        </footer>
      </main>
      {toast && (
        <div className="toast">
          <CheckCircle2 size={18} />
          <span>{toast}</span>
          <button onClick={() => setToast("")} aria-label="إغلاق">
            <X size={15} />
          </button>
        </div>
      )}
    </div>
  );
}

function screenTitle(screen: Screen) {
  return {
    overview: "نظرة عامة",
    reports: "البلاغات الميدانية",
    analytics: "التحليلات والمؤشرات",
    lexicon: "قاموس اللهجة",
  }[screen];
}

function NavButton({
  active,
  icon,
  label,
  count,
  onClick,
}: {
  active: boolean;
  icon: ReactNode;
  label: string;
  count?: number;
  onClick: () => void;
}) {
  return (
    <button className={`nav-item ${active ? "active" : ""}`} onClick={onClick}>
      {icon}
      <span>{label}</span>
      {count !== undefined && <small>{count}</small>}
    </button>
  );
}

function Overview({
  tickets,
  total,
  urgentCount,
  topArea,
  completion,
  areaCounts,
  sectorCounts,
  onNavigate,
  onHotspot,
  onCycle,
}: {
  tickets: Ticket[];
  total: number;
  urgentCount: number;
  topArea: string;
  completion: number;
  areaCounts: { district: string; count: number; urgent: number }[];
  sectorCounts: { sector: Sector; count: number }[];
  onNavigate: (screen: Screen) => void;
  onHotspot: (district: string) => void;
  onCycle: (id: string) => void;
}) {
  const maxArea = Math.max(1, ...areaCounts.map((area) => area.count));
  const recent = tickets.slice(0, 4);
  return (
    <div className="page-content">
      <section className="page-heading overview-heading">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-line" /> مركز الرصد الحضري{" "}
            <span className="eyebrow-date">• تحديث لحظي</span>
          </div>
          <h1>
            صورة المدينة <em>اليوم</em>
          </h1>
          <p>
            نظرة واضحة على ما يحدث في شوارع عمّان، وما يحتاج إلى اهتمامنا الآن.
          </p>
        </div>
        <button
          className="primary-button"
          onClick={() => onNavigate("reports")}
        >
          <Plus size={18} /> تسجيل بلاغ جديد
        </button>
      </section>

      <section className="kpi-grid">
        <KpiCard
          icon={<FileText size={19} />}
          label="إجمالي البلاغات"
          value={String(total)}
          hint="بلاغ مسجّل في المنصة"
          tone="mint"
          trend="السجل الحالي"
        />
        <KpiCard
          icon={<AlertTriangle size={19} />}
          label="بلاغات عاجلة"
          value={String(urgentCount)}
          hint="تحتاج إلى متابعة سريعة"
          tone="peach"
          trend="تتطلب انتباه"
        />
        <KpiCard
          icon={<MapPin size={19} />}
          label="المنطقة الأعلى بلاغاً"
          value={topArea}
          hint="حسب عدد البلاغات المسجلة"
          tone="blue"
          trend="الأكثر نشاطاً"
          compact
        />
        <KpiCard
          icon={<CheckCircle2 size={19} />}
          label="معدل الإنجاز"
          value={`${completion}%`}
          hint="من إجمالي البلاغات"
          tone="sage"
          trend="مؤشر المعالجة"
        />
      </section>

      <section className="hotspot-section">
        <div className="section-heading">
          <div>
            <h2>وين عمّان بحاجة إلنا؟</h2>
            <p>المناطق الأكثر وروداً في البلاغات</p>
          </div>
          <span className="section-aside">
            <span className="pulse-dot" /> أعلى ٤ مناطق
          </span>
        </div>
        <div className="hotspot-grid">
          {areaCounts.slice(0, 4).map((area, index) => (
            <button
              className={`hotspot-card ${index === 0 ? "hotspot-featured" : ""}`}
              key={area.district}
              onClick={() => onHotspot(area.district)}
            >
              <span className="hotspot-rank">0{index + 1}</span>
              <span className="hotspot-name">{area.district}</span>
              <span className="hotspot-bottom">
                <b>{area.count}</b>
                <small>بلاغات</small>
                <span className="hotspot-arrow">
                  <ArrowUpLeft size={15} />
                </span>
              </span>
              <span className="hotspot-progress">
                <i style={{ width: `${(area.count / maxArea) * 100}%` }} />
              </span>
            </button>
          ))}
        </div>
      </section>

      <section className="insights-grid">
        <div className="panel area-panel">
          <div className="panel-heading">
            <div>
              <h2>توزيع البلاغات حسب المنطقة</h2>
              <p>ترتيب تنازلي وفق عدد البلاغات المسجّلة</p>
            </div>
            <button
              className="subtle-link"
              onClick={() => onNavigate("analytics")}
            >
              عرض التحليلات <ChevronLeft size={15} />
            </button>
          </div>
          <div className="area-chart">
            {areaCounts.slice(0, 6).map((area, index) => (
              <div className="area-row" key={area.district}>
                <span className="area-label">{area.district}</span>
                <div className="area-track">
                  <i
                    style={{
                      width: `${(area.count / maxArea) * 100}%`,
                      opacity: 1 - index * 0.07,
                    }}
                  />
                </div>
                <b className="area-value">{area.count}</b>
              </div>
            ))}
          </div>
          <div className="chart-footnote">
            <span>
              <i className="legend-swatch" /> عدد البلاغات
            </span>
            <span>من أصل {total} بلاغات</span>
          </div>
        </div>
        <div className="panel sector-panel">
          <div className="panel-heading">
            <div>
              <h2>حسب القطاع الخدمي</h2>
              <p>طبيعة المشاكل الواردة</p>
            </div>
            <span className="mini-label">التوزيع العام</span>
          </div>
          <div className="sector-donut-wrap">
            <div
              className="sector-donut"
              style={{ background: donutGradient(sectorCounts) }}
            >
              <div>
                <b>{total}</b>
                <span>بلاغات</span>
              </div>
            </div>
            <div className="sector-legend">
              {sectorCounts.map((item) => (
                <div className="legend-row" key={item.sector}>
                  <span
                    className="legend-color"
                    style={{ background: sectorColors[item.sector] }}
                  />
                  <span>{shortSector(item.sector)}</span>
                  <b>{total ? Math.round((item.count / total) * 100) : 0}%</b>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className="panel recent-panel">
        <div className="panel-heading">
          <div>
            <h2>آخر البلاغات الواردة</h2>
            <p>تابع المستجدات واتخذ الإجراء المناسب</p>
          </div>
          <button className="subtle-link" onClick={() => onNavigate("reports")}>
            كل البلاغات <ChevronLeft size={15} />
          </button>
        </div>
        <div className="ticket-table">
          <div className="ticket-table-head">
            <span>البلاغ</span>
            <span>المنطقة والقطاع</span>
            <span>الأولوية</span>
            <span>الحالة</span>
            <span />
          </div>
          {recent.map((ticket) => (
            <TicketRow key={ticket.id} ticket={ticket} onCycle={onCycle} />
          ))}
        </div>
      </section>
    </div>
  );
}

function KpiCard({
  icon,
  label,
  value,
  hint,
  tone,
  trend,
  compact,
}: {
  icon: ReactNode;
  label: string;
  value: string;
  hint: string;
  tone: string;
  trend: string;
  compact?: boolean;
}) {
  return (
    <div className="kpi-card">
      <div className="kpi-top">
        <span className={`kpi-icon ${tone}`}>{icon}</span>
        <span className="kpi-trend">{trend}</span>
      </div>
      <div className={`kpi-value ${compact ? "compact-value" : ""}`}>
        {value}
      </div>
      <div className="kpi-label">{label}</div>
      <div className="kpi-hint">{hint}</div>
    </div>
  );
}

function donutGradient(items: { sector: Sector; count: number }[]) {
  const total = Math.max(
    1,
    items.reduce((sum, item) => sum + item.count, 0),
  );
  let current = 0;
  const pieces = items.map((item) => {
    const start = current;
    current += (item.count / total) * 100;
    return `${sectorColors[item.sector]} ${start}% ${current}%`;
  });
  return `conic-gradient(${pieces.join(", ")})`;
}
function shortSector(sector: Sector) {
  return {
    "البنية التحتية والطرق": "البنية التحتية والطرق",
    "النظافة والبيئة": "النظافة والبيئة",
    "الحرارة والتشجير": "الحرارة والتشجير",
    "الإنارة والمرافق": "الإنارة والمرافق",
  }[sector];
}

function TicketRow({
  ticket,
  onCycle,
}: {
  ticket: Ticket;
  onCycle: (id: string) => void;
}) {
  return (
    <div className="ticket-row">
      <div className="ticket-main-cell">
        <span
          className="ticket-sector-mark"
          style={{ background: sectorColors[ticket.sector] }}
        />
        <div>
          <b>{ticket.id}</b>
          <p>{ticket.text}</p>
        </div>
      </div>
      <div className="ticket-area-cell">
        <b>{ticket.district}</b>
        <span>{shortSector(ticket.sector)}</span>
      </div>
      <div>
        <span className={`priority-badge ${priorityClass[ticket.priority]}`}>
          <i />
          {ticket.priority}
        </span>
      </div>
      <div>
        <button
          className={`status-badge status-${statusClass(ticket.status)}`}
          onClick={() => onCycle(ticket.id)}
          title="اضغطي لتحديث الحالة"
        >
          {ticket.status}
          <ChevronDown size={12} />
        </button>
      </div>
      <div className="ticket-time">{ticket.time}</div>
    </div>
  );
}
function statusClass(status: Status) {
  return status === "جديد"
    ? "new"
    : status === "قيد المعالجة"
      ? "progress"
      : "done";
}

function ReportsPage({
  tickets,
  allCount,
  complaint,
  setComplaint,
  reporter,
  setReporter,
  selectedDistrict,
  setSelectedDistrict,
  analysis,
  onSubmit,
  onCycle,
  filterSector,
  setFilterSector,
  filterStatus,
  setFilterStatus,
  searchQuery,
  setSearchQuery,
  hotspotFilter,
  setHotspotFilter,
  onTemplate,
  onVoice,
  isListening,
  photoName,
  setPhotoName,
  fileInputRef,
  showAllTickets,
  setShowAllTickets,
}: {
  tickets: Ticket[];
  allCount: number;
  complaint: string;
  setComplaint: (value: string) => void;
  reporter: string;
  setReporter: (value: string) => void;
  selectedDistrict: string;
  setSelectedDistrict: (value: string) => void;
  analysis: ReturnType<typeof analyzeText>;
  onSubmit: () => void;
  onCycle: (id: string) => void;
  filterSector: string;
  setFilterSector: (value: string) => void;
  filterStatus: string;
  setFilterStatus: (value: string) => void;
  searchQuery: string;
  setSearchQuery: (value: string) => void;
  hotspotFilter: string;
  setHotspotFilter: (value: string) => void;
  onTemplate: (value: string) => void;
  onVoice: () => void;
  isListening: boolean;
  photoName: string;
  setPhotoName: (value: string) => void;
  fileInputRef: RefObject<HTMLInputElement>;
  showAllTickets: boolean;
  setShowAllTickets: (value: boolean) => void;
}) {
  const visibleTickets = showAllTickets ? tickets : tickets.slice(0, 6);
  return (
    <div className="page-content reports-content">
      <section className="page-heading">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-line" /> البلاغات الميدانية
          </div>
          <h1>
            صوتك يوصل، <em>والتغيير يبدأ.</em>
          </h1>
          <p>احكي لنا شو بصير بمنطقتك. اكتبي بطريقتك، وإحنا بنرتّب التفاصيل.</p>
        </div>
        <div className="heading-stat">
          <b>{allCount}</b>
          <span>بلاغ مسجّل</span>
        </div>
      </section>

      <section className="report-workspace">
        <div className="panel report-form-panel">
          <div className="form-panel-title">
            <div className="form-title-icon">
              <MessageSquareText size={19} />
            </div>
            <div>
              <h2>بلاغ جديد</h2>
              <p>ما في داعي للتصنيفات المعقدة — احكيها مثل ما هي</p>
            </div>
            <span className="optional-tag">خطوتين وبس</span>
          </div>
          <div className="field-label-row">
            <label htmlFor="complaint">شو المشكلة؟</label>
            <span>
              وصف البلاغ <b>•</b> مطلوب
            </span>
          </div>
          <div className="textarea-wrap">
            <textarea
              id="complaint"
              value={complaint}
              onChange={(event) => setComplaint(event.target.value)}
              placeholder="مثلاً: في جورة كبيرة بشارع الجامعة بتكسر السيارات..."
              maxLength={600}
            />
            <div className="textarea-tools">
              <span>{complaint.length}/600</span>
              <button
                className={`voice-button ${isListening ? "listening" : ""}`}
                onClick={onVoice}
                type="button"
              >
                <Mic size={15} />
                {isListening ? "جاري الاستماع..." : "احكي بلاغك"}
              </button>
            </div>
          </div>
          <div className="examples-block">
            <div className="examples-label">
              <Sparkles size={14} /> جرّبي مثال جاهز
            </div>
            <div className="example-chips">
              {demoExamples.map((example, index) => (
                <button key={index} onClick={() => onTemplate(example)}>
                  {
                    [
                      "حفرة في الطريق",
                      "تراكم نفايات",
                      "حرارة وتشجير",
                      "إنارة عامة",
                    ][index]
                  }
                </button>
              ))}
            </div>
          </div>
          <div className="form-grid-two">
            <div className="field-group">
              <label htmlFor="district">
                المنطقة <span>اختياري</span>
              </label>
              <div className="select-wrap">
                <MapPin size={15} />
                <select
                  id="district"
                  value={selectedDistrict}
                  onChange={(event) => setSelectedDistrict(event.target.value)}
                >
                  <option>استخراج تلقائي من النص</option>
                  {districts.map((district) => (
                    <option key={district}>{district}</option>
                  ))}
                </select>
                <ChevronDown size={15} />
              </div>
            </div>
            <div className="field-group">
              <label htmlFor="reporter">
                اسم المُبلّغ <span>اختياري</span>
              </label>
              <input
                id="reporter"
                value={reporter}
                onChange={(event) => setReporter(event.target.value)}
                placeholder="كيف منناديك؟"
              />
            </div>
          </div>
          <div className="upload-row">
            <button
              className="upload-button"
              type="button"
              onClick={() => fileInputRef.current?.click()}
            >
              <UploadCloud size={17} /> إرفاق صورة <span>اختياري</span>
            </button>
            <input
              ref={fileInputRef}
              className="visually-hidden"
              type="file"
              accept="image/*"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file && file.size > 10 * 1024 * 1024) {
                  setPhotoName("");
                  event.target.value = "";
                  window.alert("حجم الصورة أكبر من 10MB. اختاري صورة أصغر.");
                  return;
                }
                setPhotoName(file?.name ?? "");
              }}
            />
            {photoName && (
              <span className="file-name">
                <FileImage size={14} />
                {photoName}
              </span>
            )}
            <span className="upload-note">
              PNG أو JPG · حتى 10MB · ربط المرفقات بالخادم لاحقاً
            </span>
          </div>
          <div className="form-submit-row">
            <span>
              <ShieldCheck size={15} /> نسخة تجريبية — البيانات محفوظة محلياً
              على هذا الجهاز
            </span>
            <button className="primary-button submit-button" onClick={onSubmit}>
              <Send size={16} /> إرسال البلاغ
            </button>
          </div>
        </div>
        <aside className="panel analyzer-panel">
          <div className="analyzer-head">
            <div>
              <div className="analyzer-overline">
                <span className="analyzer-live-dot" /> قراءة البلاغ
              </div>
              <h2>مرآة البلاغ</h2>
              <p>كيف فهم النظام كلامك؟</p>
            </div>
            <div className="analyzer-icon">
              <AudioLines size={20} />
            </div>
          </div>
          <div
            className="analyzer-empty-state"
            style={{ display: complaint.trim() ? "none" : "flex" }}
          >
            <div className="empty-orbit">
              <Waves size={25} />
            </div>
            <b>بانتظار صوتك</b>
            <span>اكتبي بلاغك، وشوفي كيف بنفكّكه لحظياً.</span>
          </div>
          <div
            className="analysis-results"
            style={{ display: complaint.trim() ? "block" : "none" }}
          >
            <div className="analysis-confidence">
              <div>
                <span>مؤشر المطابقة التقديري</span>
                <b>{analysis.confidence}%</b>
              </div>
              <div className="confidence-track">
                <i style={{ width: `${analysis.confidence}%` }} />
              </div>
            </div>
            <div className="analysis-field">
              <span className="analysis-field-icon location">
                <MapPin size={15} />
              </span>
              <div>
                <small>الموقع المستخرج</small>
                <b>{analysis.district}</b>
              </div>
              <span
                className={`field-state ${analysis.district === "لم يُحدّد بعد" ? "pending" : ""}`}
              >
                {analysis.district === "لم يُحدّد بعد"
                  ? "غير واضح"
                  : "تم التحديد"}
              </span>
            </div>
            <div className="analysis-field">
              <span className="analysis-field-icon sector">
                <Tag size={15} />
              </span>
              <div>
                <small>القطاع المقترح</small>
                <b>{analysis.sector}</b>
              </div>
            </div>
            <div className="analysis-field">
              <span className="analysis-field-icon priority">
                <Zap size={15} />
              </span>
              <div>
                <small>الأولوية</small>
                <b>{analysis.priority}</b>
              </div>
              <span
                className={`priority-badge ${priorityClass[analysis.priority]}`}
              >
                <i />
                {analysis.priority}
              </span>
            </div>
            <div className="mapping-box">
              <div className="mapping-title">
                <span>من المحكي إلى الإداري</span>
                <span className="mapping-ai-label">توحيد المصطلح</span>
              </div>
              <div className="mapping-source">
                {analysis.phrases.length ? (
                  analysis.phrases.map((phrase) => (
                    <span key={phrase}>{phrase}</span>
                  ))
                ) : (
                  <span className="mapping-placeholder">
                    بانتظار مصطلح واضح من القاموس
                  </span>
                )}
              </div>
              <div className="mapping-arrow">
                <ArrowDownLeft size={15} />
              </div>
              <p>{analysis.formal}</p>
            </div>
          </div>
          <div className="analyzer-footnote">
            <span>
              <i /> قواعد تصنيف تجريبية
            </span>
            <span>قد يحتاج التصنيف لمراجعة بشرية</span>
          </div>
        </aside>
      </section>

      <section className="panel feed-panel">
        <div className="panel-heading feed-heading">
          <div>
            <h2>السجل الميداني</h2>
            <p>كل بلاغ إله رقم، ومسار واضح للمتابعة</p>
          </div>
          <span className="feed-count">
            {tickets.length} من {allCount} بلاغ
          </span>
        </div>
        <div className="feed-toolbar">
          <div className="search-box">
            <Search size={16} />
            <input
              value={searchQuery}
              onChange={(event) => setSearchQuery(event.target.value)}
              placeholder="ابحث برقم البلاغ أو كلمة..."
            />
          </div>
          <div className="filter-select-wrap">
            <Filter size={15} />
            <select
              value={filterSector}
              onChange={(event) => setFilterSector(event.target.value)}
            >
              <option value="الكل">كل القطاعات</option>
              {sectors.map((sector) => (
                <option key={sector}>{sector}</option>
              ))}
            </select>
            <ChevronDown size={14} />
          </div>
          <div className="filter-select-wrap">
            <select
              value={filterStatus}
              onChange={(event) => setFilterStatus(event.target.value)}
            >
              <option value="الكل">كل الحالات</option>
              {statusCycle.map((status) => (
                <option key={status}>{status}</option>
              ))}
            </select>
            <ChevronDown size={14} />
          </div>
          {hotspotFilter !== "الكل" && (
            <button
              className="active-filter"
              onClick={() => setHotspotFilter("الكل")}
            >
              {hotspotFilter}
              <X size={13} />
            </button>
          )}
        </div>
        {tickets.length ? (
          <div className="feed-list">
            {visibleTickets.map((ticket) => (
              <FeedTicket key={ticket.id} ticket={ticket} onCycle={onCycle} />
            ))}
          </div>
        ) : (
          <div className="empty-feed">
            <Search size={22} />
            <b>ما لقينا بلاغات مطابقة</b>
            <span>جرّبي تغيّري كلمات البحث أو الفلاتر.</span>
          </div>
        )}
        {tickets.length > 6 && (
          <button
            className="load-more"
            onClick={() => setShowAllTickets(!showAllTickets)}
          >
            {showAllTickets ? "عرض أقل" : "عرض باقي البلاغات"}{" "}
            <ChevronDown
              size={15}
              className={showAllTickets ? "rotate-up" : ""}
            />
          </button>
        )}
      </section>
    </div>
  );
}

function FeedTicket({
  ticket,
  onCycle,
}: {
  ticket: Ticket;
  onCycle: (id: string) => void;
}) {
  return (
    <article className="feed-ticket">
      <span
        className="feed-ticket-accent"
        style={{ background: sectorColors[ticket.sector] }}
      />
      <div className="feed-ticket-content">
        <div className="feed-ticket-top">
          <div className="feed-ticket-id">
            <b>{ticket.id}</b>
            <span>•</span>
            <span>{ticket.time}</span>
          </div>
          <div className="feed-ticket-badges">
            <span
              className={`priority-badge ${priorityClass[ticket.priority]}`}
            >
              <i />
              {ticket.priority}
            </span>
            <button
              className={`status-badge status-${statusClass(ticket.status)}`}
              onClick={() => onCycle(ticket.id)}
            >
              {ticket.status}
              <ChevronDown size={12} />
            </button>
          </div>
        </div>
        <p className="feed-ticket-text">{ticket.text}</p>
        <div className="feed-ticket-bottom">
          <div className="feed-ticket-meta">
            <span>
              <MapPin size={13} />
              {ticket.district}
            </span>
            <span>
              <Tag size={13} />
              {shortSector(ticket.sector)}
            </span>
            <span>
              <Headphones size={13} />
              {ticket.reporter}
            </span>
          </div>
          <div className="keyword-list">
            {ticket.keywords.slice(0, 2).map((word) => (
              <span key={word}>{word}</span>
            ))}
          </div>
        </div>
      </div>
    </article>
  );
}

function AnalyticsPage({
  tickets,
  areaCounts,
  sectorCounts,
  completion,
  onExport,
}: {
  tickets: Ticket[];
  areaCounts: { district: string; count: number; urgent: number }[];
  sectorCounts: { sector: Sector; count: number }[];
  completion: number;
  onExport: () => void;
}) {
  const urgent = tickets.filter((ticket) => ticket.priority === "عاجل").length;
  const inProgress = tickets.filter(
    (ticket) => ticket.status === "قيد المعالجة",
  ).length;
  const maxArea = Math.max(1, ...areaCounts.map((area) => area.count));
  return (
    <div className="page-content">
      <section className="page-heading">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-line" /> ذكاء البيانات الحضرية
          </div>
          <h1>
            من البيانات إلى <em>القرار.</em>
          </h1>
          <p>قراءة تحليلية للبلاغات تساعد فرق المدينة على تحديد الأولويات.</p>
        </div>
        <button className="outline-button" onClick={onExport}>
          <ArrowDownLeft size={16} /> تصدير البيانات CSV
        </button>
      </section>
      <section className="analytics-summary">
        <div className="analytics-stat">
          <span>إجمالي البلاغات</span>
          <b>{tickets.length}</b>
          <small>
            <FileText size={14} /> سجل في قاعدة البيانات التجريبية
          </small>
        </div>
        <div className="analytics-stat">
          <span>بلاغات عاجلة</span>
          <b className="stat-urgent">{urgent}</b>
          <small>
            <AlertTriangle size={14} /> حسب مؤشرات الخطورة
          </small>
        </div>
        <div className="analytics-stat">
          <span>قيد المعالجة</span>
          <b>{inProgress}</b>
          <small>
            <Clock3 size={14} /> تعمل عليها الفرق
          </small>
        </div>
        <div className="analytics-stat">
          <span>معدل الإنجاز</span>
          <b>{completion}%</b>
          <small>
            <TrendingUp size={14} /> من إجمالي البلاغات
          </small>
        </div>
      </section>
      <div className="analytics-main-grid">
        <section className="panel analytics-area-panel">
          <div className="panel-heading">
            <div>
              <h2>الكثافة حسب الأحياء</h2>
              <p>مقارنة عدد البلاغات بين مناطق عمّان</p>
            </div>
            <span className="mini-label">
              {areaCounts.filter((a) => a.count > 0).length} مناطق نشطة
            </span>
          </div>
          <div className="analytics-bars">
            {areaCounts.map((area, index) => (
              <div className="analytics-bar-row" key={area.district}>
                <div className="analytics-bar-title">
                  <span>{area.district}</span>
                  <b>
                    {area.count} <small>بلاغ</small>
                  </b>
                </div>
                <div className="analytics-bar-track">
                  <i style={{ width: `${(area.count / maxArea) * 100}%` }} />
                </div>
                <div className="analytics-bar-foot">
                  <span>
                    {tickets.length
                      ? Math.round((area.count / tickets.length) * 100)
                      : 0}
                    % من الإجمالي
                  </span>
                  <span>
                    {area.urgent
                      ? `${area.urgent} عاجل`
                      : "لا توجد بلاغات عاجلة"}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </section>
        <section className="panel analytics-sector-panel">
          <div className="panel-heading">
            <div>
              <h2>المشهد القطاعي</h2>
              <p>حصة كل قطاع من البلاغات</p>
            </div>
          </div>
          <div className="large-donut-wrap">
            <div
              className="sector-donut large-donut"
              style={{ background: donutGradient(sectorCounts) }}
            >
              <div>
                <b>{tickets.length}</b>
                <span>الإجمالي</span>
              </div>
            </div>
          </div>
          <div className="analytics-sector-list">
            {sectorCounts.map((item) => (
              <div className="analytics-sector-item" key={item.sector}>
                <span
                  className="legend-color"
                  style={{ background: sectorColors[item.sector] }}
                />
                <div>
                  <b>{shortSector(item.sector)}</b>
                  <span>{item.count} بلاغات</span>
                </div>
                <strong>
                  {tickets.length
                    ? Math.round((item.count / tickets.length) * 100)
                    : 0}
                  %
                </strong>
              </div>
            ))}
          </div>
        </section>
      </div>
      <section className="panel priority-panel">
        <div className="panel-heading">
          <div>
            <h2>مؤشر الاستجابة</h2>
            <p>توزيع الحالات وفق مستوى الأولوية وسير المعالجة</p>
          </div>
          <span className="mini-label">ملخص تشغيلي</span>
        </div>
        <div className="priority-overview">
          <div className="priority-overview-item">
            <span className="priority-dot urgent-dot" />
            <div>
              <b>{urgent}</b>
              <span>عاجل</span>
            </div>
            <small>أولوية مرتفعة</small>
          </div>
          <div className="priority-overview-item">
            <span className="priority-dot medium-dot" />
            <div>
              <b>
                {tickets.filter((ticket) => ticket.priority === "متوسط").length}
              </b>
              <span>متوسط</span>
            </div>
            <small>متابعة ضمن الجدول</small>
          </div>
          <div className="priority-overview-item">
            <span className="priority-dot normal-dot" />
            <div>
              <b>
                {
                  tickets.filter((ticket) => ticket.priority === "اعتيادي")
                    .length
                }
              </b>
              <span>اعتيادي</span>
            </div>
            <small>معالجة دورية</small>
          </div>
          <div className="priority-overview-item">
            <span className="priority-dot done-dot" />
            <div>
              <b>
                {tickets.filter((ticket) => ticket.status === "مُنجز").length}
              </b>
              <span>مُنجز</span>
            </div>
            <small>أُغلق بنجاح</small>
          </div>
        </div>
      </section>
      <div className="data-note">
        <ShieldCheck size={16} />
        <span>
          ملاحظة منهجية: هذه النسخة تعرض بيانات تجريبية وقواعد تصنيف أولية
          لأغراض تجربة الواجهة. تُستبدل بمحرك NLP موثوق عند ربط النموذج الخلفي.
        </span>
      </div>
    </div>
  );
}

function LexiconPage({ tickets }: { tickets: Ticket[] }) {
  const [query, setQuery] = useState("");
  const visible = lexicon.filter((entry) =>
    `${entry.phrase} ${entry.meaning} ${entry.sector}`.includes(query),
  );
  return (
    <div className="page-content">
      <section className="page-heading">
        <div>
          <div className="eyebrow">
            <span className="eyebrow-line" /> فهم اللهجة المحلية
          </div>
          <h1>
            لغة الشارع، <em>بمعنى واضح.</em>
          </h1>
          <p>
            قاموس يربط تعابير الناس بالتوصيفات البلدية — عشان ما يضيع المعنى بين
            الاثنين.
          </p>
        </div>
        <div className="lexicon-counter">
          <AudioLines size={18} />
          <b>{lexicon.length}</b>
          <span>مصطلحات مرصودة</span>
        </div>
      </section>
      <section className="lexicon-intro">
        <div className="lexicon-intro-icon">
          <Waves size={24} />
        </div>
        <div>
          <b>كل كلمة إلها دلالة</b>
          <p>
            المصطلحات التالية أمثلة أولية من البلاغات التجريبية، ويمكن توسيعها
            ومراجعتها من فرق الرصد.
          </p>
        </div>
        <div className="lexicon-intro-stat">
          <b>
            {tickets.reduce((sum, ticket) => sum + ticket.keywords.length, 0)}
          </b>
          <span>كلمة مفتاحية في السجل الحالي</span>
        </div>
      </section>
      <section className="panel lexicon-panel">
        <div className="panel-heading">
          <div>
            <h2>المفردات والتوحيد الإداري</h2>
            <p>من التعبير المحكي إلى التوصيف الرسمي</p>
          </div>
          <div className="search-box lexicon-search">
            <Search size={16} />
            <input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="ابحث عن مصطلح..."
            />
          </div>
        </div>
        <div className="lexicon-table">
          <div className="lexicon-table-head">
            <span>التعبير المحكي</span>
            <span>المعنى الإداري الموحّد</span>
            <span>القطاع</span>
            <span>التكرار</span>
          </div>
          {visible.map((entry) => (
            <div className="lexicon-row" key={entry.phrase}>
              <div className="lexicon-phrase">
                <span className="quote-mark">“</span>
                <b>{entry.phrase}</b>
              </div>
              <div className="lexicon-meaning">
                <ArrowDownLeft size={15} />
                <span>{entry.meaning}</span>
              </div>
              <div>
                <span className="sector-chip">
                  <i
                    style={{ background: sectorColors[entry.sector as Sector] }}
                  />
                  {entry.sector}
                </span>
              </div>
              <div className="lexicon-frequency">
                <b>{entry.count}</b>
                <span>مرة</span>
                <div>
                  <i style={{ width: `${(entry.count / 24) * 100}%` }} />
                </div>
              </div>
            </div>
          ))}
          {visible.length === 0 && (
            <div className="empty-feed">
              <Search size={22} />
              <b>ما لقينا مصطلح مطابق</b>
            </div>
          )}
        </div>
      </section>
      <div className="data-note">
        <Sparkles size={16} />
        <span>
          القاموس قابل للتطوير: إضافة مرادفات محلية، مراجعة التوصيفات، وقياس
          تكرار المفردات على مستوى كل منطقة.
        </span>
      </div>
    </div>
  );
}

type SpeechRecognitionLike = {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult:
    | ((event: {
        results: ArrayLike<ArrayLike<{ transcript: string }>>;
      }) => void)
    | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start: () => void;
};

export default App;
