import { useState, useEffect, useRef } from "react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import "./App.css";

interface Draft {
  id: string;
  title: string;
  content: string;
  tags: string[];
  media_files: string[];
  created_at: string;
  updated_at: string;
}

interface Account {
  id: string;
  platform_id: string;
  platform_name: string;
  account_name: string;
  status: number;
}

interface Task {
  id: string;
  status: string;
  publish_url?: string;
  error_message?: string;
  run_at?: string;
  completed_at?: string;
  draft_title: string;
  account_name: string;
  platform_name: string;
  platform_id?: string;
}

interface TaskProgress {
  task_id: string;
  status: string;
  percent?: number;
  message?: string;
}

// Platform brand SVG icons (source: Simple Icons) with official brand colors
const PLATFORM_ICONS: Record<string, { color: string; path: string }> = {
  xhs: {
    color: "#FF2442",
    path: "M22.405 9.879c.002.016.01.02.07.019h.725a.797.797 0 0 0 .78-.972.794.794 0 0 0-.884-.618.795.795 0 0 0-.692.794c0 .101-.002.666.001.777zm-11.509 4.808c-.203.001-1.353.004-1.685.003a2.528 2.528 0 0 1-.766-.126.025.025 0 0 0-.03.014L7.7 16.127a.025.025 0 0 0 .01.032c.111.06.336.124.495.124.66.01 1.32.002 1.981 0 .01 0 .02-.006.023-.015l.712-1.545a.025.025 0 0 0-.024-.036zM.477 9.91c-.071 0-.076.002-.076.01a.834.834 0 0 0-.01.08c-.027.397-.038.495-.234 3.06-.012.24-.034.389-.135.607-.026.057-.033.042.003.112.046.092.681 1.523.787 1.74.008.015.011.02.017.02.008 0 .033-.026.047-.044.147-.187.268-.391.371-.606.306-.635.44-1.325.486-1.706.014-.11.021-.22.03-.33l.204-2.616.022-.293c.003-.029 0-.033-.03-.034zm7.203 3.757a1.427 1.427 0 0 1-.135-.607c-.004-.084-.031-.39-.235-3.06a.443.443 0 0 0-.01-.082c-.004-.011-.052-.008-.076-.008h-1.48c-.03.001-.034.005-.03.034l.021.293c.076.982.153 1.964.233 2.946.05.4.186 1.085.487 1.706.103.215.223.419.37.606.015.018.037.051.048.049.02-.003.742-1.642.804-1.765.036-.07.03-.055.003-.112zm3.861-.913h-.872a.126.126 0 0 1-.116-.178l1.178-2.625a.025.025 0 0 0-.023-.035l-1.318-.003a.148.148 0 0 1-.135-.21l.876-1.954a.025.025 0 0 0-.023-.035h-1.56c-.01 0-.02.006-.024.015l-.926 2.068c-.085.169-.314.634-.399.938a.534.534 0 0 0-.02.191.46.46 0 0 0 .23.378.981.981 0 0 0 .46.119h.59c.041 0-.688 1.482-.834 1.972a.53.53 0 0 0-.023.172.465.465 0 0 0 .23.398c.15.092.342.12.475.12l1.66-.001c.01 0 .02-.006.023-.015l.575-1.28a.025.025 0 0 0-.024-.035zm-6.93-4.937H3.1a.032.032 0 0 0-.034.033c0 1.048-.01 2.795-.01 6.829 0 .288-.269.262-.28.262h-.74c-.04.001-.044.004-.04.047.001.037.465 1.064.555 1.263.01.02.03.033.051.033.157.003.767.009.938-.014.153-.02.3-.06.438-.132.3-.156.49-.419.595-.765.052-.172.075-.353.075-.533.002-2.33 0-4.66-.007-6.991a.032.032 0 0 0-.032-.032zm11.784 6.896c0-.014-.01-.021-.024-.022h-1.465c-.048-.001-.049-.002-.05-.049v-4.66c0-.072-.005-.07.07-.07h.863c.08 0 .075.004.075-.074V8.393c0-.082.006-.076-.08-.076h-3.5c-.064 0-.075-.006-.075.073v1.445c0 .083-.006.077.08.077h.854c.075 0 .07-.004.07.07v4.624c0 .095.008.084-.085.084-.37 0-1.11-.002-1.304 0-.048.001-.06.03-.06.03l-.697 1.519s-.014.025-.008.036c.006.01.013.008.058.008 1.748.003 3.495.002 5.243.002.03-.001.034-.006.035-.033v-1.539zm4.177-3.43c0 .013-.007.023-.02.024-.346.006-.692.004-1.037.004-.014-.002-.022-.01-.022-.024-.005-.434-.007-.869-.01-1.303 0-.072-.006-.071.07-.07l.733-.003c.041 0 .081.002.12.015.093.025.16.107.165.204.006.431.002 1.153.001 1.153zm2.67.244a1.953 1.953 0 0 0-.883-.222h-.18c-.04-.001-.04-.003-.042-.04V10.21c0-.132-.007-.263-.025-.394a1.823 1.823 0 0 0-.153-.53 1.533 1.533 0 0 0-.677-.71 2.167 2.167 0 0 0-1-.258c-.153-.003-.567 0-.72 0-.07 0-.068.004-.068-.065V7.76c0-.031-.01-.041-.046-.039H17.93s-.016 0-.023.007c-.006.006-.008.012-.008.023v.546c-.008.036-.057.015-.082.022h-.95c-.022.002-.028.008-.03.032v1.481c0 .09-.004.082.082.082h.913c.082 0 .072.128.072.128V11.19s.003.117-.06.117h-1.482c-.068 0-.06.082-.06.082v1.445s-.01.068.064.068h1.457c.082 0 .076-.006.076.079v3.225c0 .088-.007.081.082.081h1.43c.09 0 .082.007.082-.08v-3.27c0-.029.006-.035.033-.035l2.323-.003c.098 0 .191.02.28.061a.46.46 0 0 1 .274.407c.008.395.003.79.003 1.185 0 .259-.107.367-.33.367h-1.218c-.023.002-.029.008-.028.033.184.437.374.871.57 1.303a.045.045 0 0 0 .04.026c.17.005.34.002.51.003.15-.002.517.004.666-.01a2.03 2.03 0 0 0 .408-.075c.59-.18.975-.698.976-1.313v-1.981c0-.128-.01-.254-.034-.38 0 .078-.029-.641-.724-.998z"
  },
  douyin: {
    color: "#FE2C55",
    path: "M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z"
  },
  bilibili: {
    color: "#00A1D6",
    path: "M17.813 4.653h.854c1.51.054 2.769.578 3.773 1.574 1.004.995 1.524 2.249 1.56 3.76v7.36c-.036 1.51-.556 2.769-1.56 3.773s-2.262 1.524-3.773 1.56H5.333c-1.51-.036-2.769-.556-3.773-1.56S.036 18.858 0 17.347v-7.36c.036-1.511.556-2.765 1.56-3.76 1.004-.996 2.262-1.52 3.773-1.574h.774l-1.174-1.12a1.234 1.234 0 0 1-.373-.906c0-.356.124-.658.373-.907l.027-.027c.267-.249.573-.373.92-.373.347 0 .653.124.92.373L9.653 4.44c.071.071.134.142.187.213h4.267a.836.836 0 0 1 .16-.213l2.853-2.747c.267-.249.573-.373.92-.373.347 0 .662.151.929.4.267.249.391.551.391.907 0 .355-.124.657-.373.906zM5.333 7.24c-.746.018-1.373.276-1.88.773-.506.498-.769 1.13-.786 1.894v7.52c.017.764.28 1.395.786 1.893.507.498 1.134.756 1.88.773h13.334c.746-.017 1.373-.275 1.88-.773.506-.498.769-1.129.786-1.893v-7.52c-.017-.765-.28-1.396-.786-1.894-.507-.497-1.134-.755-1.88-.773zM8 11.107c.373 0 .684.124.933.373.25.249.383.569.4.96v1.173c-.017.391-.15.711-.4.96-.249.25-.56.374-.933.374s-.684-.125-.933-.374c-.25-.249-.383-.569-.4-.96V12.44c0-.373.129-.689.386-.947.258-.257.574-.386.947-.386zm8 0c.373 0 .684.124.933.373.25.249.383.569.4.96v1.173c-.017.391-.15.711-.4.96-.249.25-.56.374-.933.374s-.684-.125-.933-.374c-.25-.249-.383-.569-.4-.96V12.44c.017-.391.15-.711.4-.96.249-.249.56-.373.933-.373Z"
  },
  weibo: {
    color: "#DF2029",
    path: "M10.098 20.323c-3.977.391-7.414-1.406-7.672-4.02-.259-2.609 2.759-5.047 6.74-5.441 3.979-.394 7.413 1.404 7.671 4.018.259 2.6-2.759 5.049-6.737 5.439l-.002.004zM9.05 17.219c-.384.616-1.208.884-1.829.602-.612-.279-.793-.991-.406-1.593.379-.595 1.176-.861 1.793-.601.622.263.82.972.442 1.592zm1.27-1.627c-.141.237-.449.353-.689.253-.236-.09-.313-.361-.177-.586.138-.227.436-.346.672-.24.239.09.315.36.18.601l.014-.028zm.176-2.719c-1.893-.493-4.033.45-4.857 2.118-.836 1.704-.026 3.591 1.886 4.21 1.983.64 4.318-.341 5.132-2.179.8-1.793-.201-3.642-2.161-4.149zm7.563-1.224c-.346-.105-.57-.18-.405-.615.375-.977.42-1.804 0-2.404-.781-1.112-2.915-1.053-5.364-.03 0 0-.766.331-.571-.271.376-1.217.315-2.224-.27-2.809-1.338-1.337-4.869.045-7.888 3.08C1.309 10.87 0 13.273 0 15.348c0 3.981 5.099 6.395 10.086 6.395 6.536 0 10.888-3.801 10.888-6.82 0-1.822-1.547-2.854-2.915-3.284v.01zm1.908-5.092c-.766-.856-1.908-1.187-2.96-.962-.436.09-.706.511-.616.932.09.42.511.691.932.602.511-.105 1.067.044 1.442.465.376.421.466.977.316 1.473-.136.406.089.856.51.992.405.119.857-.105.992-.512.33-1.021.12-2.178-.646-3.035l.03.045zm2.418-2.195c-1.576-1.757-3.905-2.419-6.054-1.968-.496.104-.812.587-.706 1.081.104.496.586.813 1.082.707 1.532-.331 3.185.15 4.296 1.383 1.112 1.246 1.429 2.943.947 4.416-.165.48.106 1.007.586 1.157.479.165.991-.104 1.157-.586.675-2.088.241-4.478-1.338-6.235l.03.045z"
  },
  zhihu: {
    color: "#0084FF",
    path: "M5.721 0C2.251 0 0 2.25 0 5.719V18.28C0 21.751 2.252 24 5.721 24h12.56C21.751 24 24 21.75 24 18.281V5.72C24 2.249 21.75 0 18.281 0zm1.964 4.078c-.271.73-.5 1.434-.68 2.11h4.587c.545-.006.445 1.168.445 1.171H9.384a58.104 58.104 0 01-.112 3.797h2.712c.388.023.393 1.251.393 1.266H9.183a9.223 9.223 0 01-.408 2.102l.757-.604c.452.456 1.512 1.712 1.906 2.177.473.681.063 2.081.063 2.081l-2.794-3.382c-.653 2.518-1.845 3.607-1.845 3.607-.523.468-1.58.82-2.64.516 2.218-1.73 3.44-3.917 3.667-6.497H4.491c0-.015.197-1.243.806-1.266h2.71c.024-.32.086-3.254.086-3.797H6.598c-.136.406-.158.447-.268.753-.594 1.095-1.603 1.122-1.907 1.155.906-1.821 1.416-3.6 1.591-4.064.425-1.124 1.671-1.125 1.671-1.125zM13.078 6h6.377v11.33h-2.573l-2.184 1.373-.401-1.373h-1.219zm1.313 1.219v8.86h.623l.263.937 1.455-.938h1.456v-8.86z"
  },
  toutiao: {
    color: "#E43C3F",
    path: "M19.8772 1.4685L24 2.5326v18.9426l-4.1228 1.0563V1.4685zm-13.3481 9.428l4.115 1.0641v8.9786l-4.115 1.0642v-11.107zM0 2.572l4.115 1.0642v16.7354L0 21.428V2.572zm17.4553 5.6205v11.107l-4.1228-1.0642V9.2568l4.1228-1.0642z"
  },
  baijiahao: {
    color: "#2B58F9",
    path: "M9.154 0C7.71 0 6.54 1.658 6.54 3.707c0 2.051 1.171 3.71 2.615 3.71 1.446 0 2.614-1.659 2.614-3.71C11.768 1.658 10.6 0 9.154 0zm7.025.594C14.86.58 13.347 2.589 13.2 3.927c-.187 1.745.25 3.487 2.179 3.735 1.933.25 3.175-1.806 3.422-3.364.252-1.555-.995-3.364-2.362-3.674a1.218 1.218 0 0 0-.261-.03zM3.582 5.535a2.811 2.811 0 0 0-.156.008c-2.118.19-2.428 3.24-2.428 3.24-.287 1.41.686 4.425 3.297 3.864 2.617-.561 2.262-3.68 2.183-4.362-.125-1.018-1.292-2.773-2.896-2.75zm16.534 1.753c-2.308 0-2.617 2.119-2.617 3.616 0 1.43.121 3.425 2.988 3.362 2.867-.063 2.553-3.238 2.553-3.988 0-.745-.62-2.99-2.924-2.99zm-8.264 2.478c-1.424.014-2.708.925-3.323 1.947-1.118 1.868-2.863 3.05-3.112 3.363-.25.309-3.61 2.116-2.864 5.42.746 3.301 3.365 3.237 3.365 3.237s1.93.19 4.171-.31c2.24-.495 4.17.123 4.17.123s5.233 1.748 6.665-1.616c1.43-3.364-.808-5.109-.808-5.109s-2.99-2.306-4.736-4.798c-1.072-1.665-2.348-2.268-3.528-2.257zm-2.234 3.84l1.542.024v8.197H7.758c-1.47-.291-2.055-1.292-2.13-1.462-.072-.173-.488-.976-.268-2.343.635-2.049 2.447-2.196 2.447-2.196h1.81zm3.964 2.39v3.881c.096.413.612.488.612.488h1.614v-4.343h1.689v5.782h-3.915c-1.517-.39-1.59-1.465-1.59-1.465v-4.317zm-5.458 1.147c-.66.197-.978.708-1.05.928-.076.22-.247.78-.1 1.269.294 1.095 1.248 1.144 1.248 1.144h1.37v-3.34z"
  }
};

function PlatformIcon({ platformId, size = 22 }: { platformId: string; size?: number }) {
  const icon = PLATFORM_ICONS[platformId];
  if (!icon) {
    return <span style={{ fontSize: size * 0.6, fontWeight: 700 }}>{platformId.substring(0, 2).toUpperCase()}</span>;
  }
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill={icon.color} xmlns="http://www.w3.org/2000/svg">
      <path d={icon.path} />
    </svg>
  );
}

const formatLocalTime = (utcString?: string) => {
  if (!utcString) return "";
  const normalized = utcString.replace(" ", "T") + "Z";
  const date = new Date(normalized);
  if (isNaN(date.getTime())) return utcString;
  
  const pad = (n: number) => n.toString().padStart(2, '0');
  const yyyy = date.getFullYear();
  const MM = pad(date.getMonth() + 1);
  const dd = pad(date.getDate());
  const hh = pad(date.getHours());
  const mm = pad(date.getMinutes());
  const ss = pad(date.getSeconds());
  
  return `${yyyy}-${MM}-${dd} ${hh}:${mm}:${ss}`;
};

function App() {
  // Navigation & General UI
  const [activeTab, setActiveTab] = useState<"workspace" | "accounts" | "logs" | "license" | "analytics" | "calendar">("workspace");
  const [showLoginModal, setShowLoginModal] = useState(false);
  const [licenseKeyInput, setLicenseKeyInput] = useState("");
  
  // Licensing Info
  const [licenseTier, setLicenseTier] = useState("free");
  const licenseExpiry = "永不过期";
  
  // Drafts & Editor
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [activeDraftId, setActiveDraftId] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [tagsInput, setTagsInput] = useState("");
  const [mediaFilesInput, setMediaFilesInput] = useState("");
  const [selectedAccounts, setSelectedAccounts] = useState<string[]>([]);
  
  // Sub-tabs & Editor Modal (UI Optimizations)
  const [showEditorModal, setShowEditorModal] = useState(false);
  const [editorMode, setEditorMode] = useState<"new" | "edit">("new");
  const [workspaceSubTab, setWorkspaceSubTab] = useState<"drafts" | "scheduled" | "sent">("drafts");

  // Module A: Scheduled Publishing
  const [isScheduled, setIsScheduled] = useState(false);
  const [scheduledTime, setScheduledTime] = useState("");
  const [scheduledTasks, setScheduledTasks] = useState<any[]>([]);

  // Module B: Analytics Dashboard
  const [analyticsData, setAnalyticsData] = useState<any>(null);
  const [analyticsDays, setAnalyticsDays] = useState(7);
  const [analyticsPlatform, setAnalyticsPlatform] = useState("all");

  // Module C: Batch Management
  const [batchMode, setBatchMode] = useState(false);
  const [selectedDraftIds, setSelectedDraftIds] = useState<string[]>([]);
  const [searchText, setSearchText] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [sortBy, setSortBy] = useState("updated_at_desc");
  const [draftCategory, setDraftCategory] = useState("");

  // Module D: Content Calendar
  const [currentYear, setCurrentYear] = useState(new Date().getFullYear());
  const [currentMonth, setCurrentMonth] = useState(new Date().getMonth());
  const [selectedCalendarDate, setSelectedCalendarDate] = useState<Date | null>(new Date());

  // Accounts & Binding
  const [accounts, setAccounts] = useState<Account[]>([]);
  const [cdpNickname, setCdpNickname] = useState("");
  const [cdpPlatform, setCdpPlatform] = useState("xhs");
  const [bindingStatus, setBindingStatus] = useState("");
  const [showAccountModal, setShowAccountModal] = useState(false);
  const [isBinding, setIsBinding] = useState(false);
  const [isDragOver, setIsDragOver] = useState(false);
  const pollingRef = useRef<any>(null);

  // Confirm Modal (replaces browser confirm() which is broken in Tauri webview)
  const [confirmModal, setConfirmModal] = useState<{
    visible: boolean;
    title: string;
    message: string;
    onConfirm: () => void;
  }>({ visible: false, title: "", message: "", onConfirm: () => {} });

  const showConfirmDialog = (title: string, message: string, onConfirm: () => void) => {
    setConfirmModal({ visible: true, title, message, onConfirm });
  };

  const closeConfirmDialog = () => {
    setConfirmModal({ visible: false, title: "", message: "", onConfirm: () => {} });
  };

  // User Feedback States & Handler
  const [showFeedbackModal, setShowFeedbackModal] = useState(false);
  const [feedbackRating, setFeedbackRating] = useState("😍");
  const [feedbackContent, setFeedbackContent] = useState("");
  const [feedbackContact, setFeedbackContact] = useState("");
  const [feedbackIncludeLogs, setFeedbackIncludeLogs] = useState(true);
  const [feedbackSubmitting, setFeedbackSubmitting] = useState(false);
  const [feedbackMessage, setFeedbackMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);

  const handleFeedbackSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!feedbackContent.trim()) {
      setFeedbackMessage({ type: "error", text: "请输入反馈或吐槽内容哦！" });
      return;
    }

    setFeedbackSubmitting(true);
    setFeedbackMessage(null);

    const logsString = feedbackIncludeLogs 
      ? logConsoleLines.slice(-50).map(l => `[${l.type}] ${l.msg}`).join("\n")
      : "";

    try {
      const res = await invoke<string>("submit_feedback", {
        rating: feedbackRating,
        content: feedbackContent,
        contact: feedbackContact,
        includeLogs: feedbackIncludeLogs,
        logs: logsString,
      });

      if (res === "MOCK_SUCCESS") {
        setFeedbackMessage({ type: "success", text: "提交成功！本地 Mock 调试已打印数据。" });
      } else {
        setFeedbackMessage({ type: "success", text: "提交成功！感谢您的宝贵建议。" });
      }
      setFeedbackContent("");
      // Auto close after 2s
      setTimeout(() => {
        setShowFeedbackModal(false);
        setFeedbackMessage(null);
      }, 2000);
    } catch (err: any) {
      setFeedbackMessage({ type: "error", text: `提交失败: ${err.message || err}` });
    } finally {
      setFeedbackSubmitting(false);
    }
  };

  // Tasks & Real-time Logs
  const [tasks, setTasks] = useState<Task[]>([]);
  const [logConsoleLines, setLogConsoleLines] = useState<Array<{ type: string; msg: string }>>([
    { type: "system", msg: "[系统] 控制台准备就绪。等待任务执行..." }
  ]);
  
  const consoleBottomRef = useRef<HTMLDivElement>(null);

  // Load initial data on mount
  useEffect(() => {
    loadDrafts();
    loadAccounts();
    loadTasks();
    checkLicenseInfo();

    // Listen to real-time RPA progress events from Python Sidecar
    const unlistenProgress = listen<TaskProgress>("publish-progress", (event) => {
      const { task_id, status, percent, message } = event.payload;
      let logMsg = `[Task ${task_id.substring(0, 8)}] `;
      if (percent !== undefined && percent !== null) {
        logMsg += `(${percent}%) `;
      }
      if (message) {
        logMsg += message;
      } else {
        logMsg += `状态变更为: ${status}`;
      }

      let type = "rpa";
      if (status === "success") type = "success";
      if (status === "failed") type = "error";

      setLogConsoleLines((prev) => [...prev, { type, msg: logMsg }]);
    });

    const unlistenTasks = listen("tasks-updated", () => {
      loadTasks();
    });

    const unlistenDraftCreated = listen("draft-created", () => {
      loadDrafts();
      loadTasks();
    });

    const unlistenCooldown = listen<{ jitter_seconds: number }>("scheduler-cooldown", (event) => {
      setLogConsoleLines((prev) => [
        ...prev,
        { type: "system", msg: `[冷却中] 正在等待 ${event.payload.jitter_seconds} 秒 (随机防封延迟)，随后发布下一个账号...` }
      ]);
    });

    const unlistenStatusChanged = listen<{ task_id: string; status: string; error?: string }>("task-status-changed", (event) => {
      loadTasks();
      const { task_id, status, error } = event.payload;
      if (status === "failed" && error) {
        setLogConsoleLines((prev) => [
          ...prev,
          { type: "error", msg: `[任务 ${task_id.substring(0, 8)}] 执行失败: ${error}` }
        ]);
      }
    });

    return () => {
      unlistenProgress.then((f) => f());
      unlistenTasks.then((f) => f());
      unlistenDraftCreated.then((f) => f());
      unlistenCooldown.then((f) => f());
      unlistenStatusChanged.then((f) => f());
      if (pollingRef.current) {
        clearInterval(pollingRef.current);
      }
    };
  }, []);

  // Listen for native drag-drop events when the editor modal is open
  useEffect(() => {
    if (!showEditorModal) return;

    let isMounted = true;
    const unlistenDropPromise = listen<{ paths: string[] }>("tauri://drag-drop", (event) => {
      if (!isMounted) return;
      setIsDragOver(false);
      const paths = event.payload.paths;
      if (paths && paths.length > 0) {
        setMediaFilesInput((prev) => {
          const existing = prev.split(",")
            .map(p => p.trim())
            .filter(Boolean);
          const combined = [...existing, ...paths];
          return Array.from(new Set(combined)).join(", ");
        });
      }
    });

    const unlistenLeavePromise = listen("tauri://drag-leave", () => {
      if (!isMounted) return;
      setIsDragOver(false);
    });

    return () => {
      isMounted = false;
      unlistenDropPromise.then((f) => f());
      unlistenLeavePromise.then((f) => f());
    };
  }, [showEditorModal]);

  // Auto-scroll log terminal
  useEffect(() => {
    if (consoleBottomRef.current) {
      consoleBottomRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [logConsoleLines]);

  const loadDrafts = async () => {
    try {
      const list = await invoke<Draft[]>("list_drafts");
      setDrafts(list);
    } catch (e) {
      console.error(e);
    }
  };

  const loadAccounts = async () => {
    try {
      const list = await invoke<Account[]>("list_accounts");
      setAccounts(list);
    } catch (e) {
      console.error(e);
    }
  };

  const loadTasks = async () => {
    try {
      const list = await invoke<Task[]>("list_tasks");
      setTasks(list);
      loadScheduledTasks();
    } catch (e) {
      console.error(e);
    }
  };

  const loadScheduledTasks = async () => {
    try {
      const list = await invoke<any[]>("list_scheduled_tasks");
      setScheduledTasks(list);
    } catch (e) {
      console.error(e);
    }
  };

  const loadAnalyticsData = async () => {
    try {
      const platformParam = analyticsPlatform === "all" ? null : analyticsPlatform;
      const data = await invoke<any>("get_publish_stats", {
        days: analyticsDays,
        platformId: platformParam
      });
      setAnalyticsData(data);
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    if (activeTab === "analytics") {
      loadAnalyticsData();
    }
  }, [activeTab, analyticsDays, analyticsPlatform]);

  // Helpers
  const convertLocalToUtcString = (localTimeStr: string) => {
    if (!localTimeStr) return null;
    const date = new Date(localTimeStr);
    if (isNaN(date.getTime())) return null;
    
    const pad = (n: number) => n.toString().padStart(2, '0');
    const yyyy = date.getUTCFullYear();
    const MM = pad(date.getUTCMonth() + 1);
    const dd = pad(date.getUTCDate());
    const hh = pad(date.getUTCHours());
    const mm = pad(date.getUTCMinutes());
    const ss = pad(date.getUTCSeconds());
    
    return `${yyyy}-${MM}-${dd} ${hh}:${mm}:${ss}`;
  };

  const getCountdownText = (scheduledAtStr?: string) => {
    if (!scheduledAtStr) return "";
    const normalized = scheduledAtStr.replace(" ", "T") + "Z";
    const target = new Date(normalized);
    const diff = target.getTime() - Date.now();
    if (diff <= 0) return "即将执行...";
    
    const minutes = Math.floor(diff / 60000);
    if (minutes < 60) return `${minutes} 分钟后`;
    
    const hours = Math.floor(minutes / 60);
    const remMinutes = minutes % 60;
    if (hours < 24) return `${hours} 小时 ${remMinutes} 分钟后`;
    
    const days = Math.floor(hours / 24);
    const remHours = hours % 24;
    return `${days} 天 ${remHours} 小时后`;
  };

  const handleCancelScheduledTask = async (taskId: string) => {
    try {
      await invoke("cancel_scheduled_task", { taskId });
      setLogConsoleLines(prev => [...prev, { type: "system", msg: `[定时任务] 取消任务 ${taskId.substring(0,8)} 成功` }]);
      loadTasks();
    } catch (e) {
      alert(`取消失败: ${e}`);
    }
  };

  const handleDuplicateDraft = async (sourceId: string, event: React.MouseEvent) => {
    event.stopPropagation();
    try {
      await invoke("duplicate_draft", { sourceId });
      loadDrafts();
      setLogConsoleLines(prev => [...prev, { type: "success", msg: `[草稿箱] 稿件复制成功` }]);
    } catch (e) {
      alert(`复制失败: ${e}`);
    }
  };

  const handleBatchDeleteDrafts = async () => {
    if (selectedDraftIds.length === 0) {
      alert("请选择要删除的草稿！");
      return;
    }
    showConfirmDialog("批量删除", `确定要删除选中的 ${selectedDraftIds.length} 篇草稿吗？此操作不可撤销。`, async () => {
      closeConfirmDialog();
      try {
        await invoke("batch_delete_drafts", { ids: selectedDraftIds });
        setSelectedDraftIds([]);
        setBatchMode(false);
        loadDrafts();
      } catch (e) {
        alert(`删除失败: ${e}`);
      }
    });
  };

  const getFilteredDrafts = () => {
    let result = [...drafts];
    
    if (searchText.trim()) {
      const q = searchText.toLowerCase();
      result = result.filter(d => 
        (d.title && d.title.toLowerCase().includes(q)) || 
        (d.content && d.content.toLowerCase().includes(q))
      );
    }
    
    if (categoryFilter !== "all") {
      result = result.filter(d => (d as any).category === categoryFilter);
    }
    
    result.sort((a, b) => {
      if (sortBy === "created_at_desc") {
        return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
      } else if (sortBy === "created_at_asc") {
        return new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
      } else if (sortBy === "updated_at_desc") {
        return new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime();
      } else if (sortBy === "updated_at_asc") {
        return new Date(a.updated_at).getTime() - new Date(b.updated_at).getTime();
      }
      return 0;
    });
    
    return result;
  };

  const getUniqueCategories = () => {
    const cats = drafts.map(d => (d as any).category).filter(Boolean);
    return Array.from(new Set(cats));
  };

  const getDailyStatsData = () => {
    if (!analyticsData?.daily_stats) return [];
    const dateMap: Record<string, { date: string; successes: number; failures: number }> = {};
    const numDays = analyticsDays;
    for (let i = numDays - 1; i >= 0; i--) {
      const d = new Date();
      d.setDate(d.getDate() - i);
      const dateStr = d.toISOString().split("T")[0];
      dateMap[dateStr] = { date: dateStr, successes: 0, failures: 0 };
    }
    analyticsData.daily_stats.forEach((item: any) => {
      if (dateMap[item.date]) {
        dateMap[item.date].successes += item.successes;
        dateMap[item.date].failures += item.failures;
      }
    });
    return Object.values(dateMap).sort((a, b) => a.date.localeCompare(b.date));
  };

  const renderTrendChart = () => {
    const dailyList = getDailyStatsData();
    if (dailyList.length === 0) return <div className="empty-analytics">暂无趋势数据</div>;
    
    const maxVal = Math.max(...dailyList.map(d => d.successes + d.failures), 5);
    const height = 180;
    const width = 500;
    const paddingLeft = 30;
    const paddingRight = 10;
    const paddingTop = 15;
    const paddingBottom = 25;
    
    const chartWidth = width - paddingLeft - paddingRight;
    const chartHeight = height - paddingTop - paddingBottom;
    
    const barWidth = Math.min(30, (chartWidth / dailyList.length) * 0.6);
    const spacing = (chartWidth / dailyList.length) - barWidth;
    
    return (
      <svg viewBox={`0 0 ${width} ${height}`} className="bar-chart-svg">
        {[0, 0.25, 0.5, 0.75, 1].map((ratio, idx) => {
          const y = paddingTop + chartHeight * (1 - ratio);
          const val = Math.round(maxVal * ratio);
          return (
            <g key={idx}>
              <line x1={paddingLeft} y1={y} x2={width - paddingRight} y2={y} className="grid-line" />
              <text x={paddingLeft - 8} y={y + 4} textAnchor="end" className="axis-label">{val}</text>
            </g>
          );
        })}
        
        {dailyList.map((item, idx) => {
          const total = item.successes + item.failures;
          const successHeight = total > 0 ? (item.successes / maxVal) * chartHeight : 0;
          const failureHeight = total > 0 ? (item.failures / maxVal) * chartHeight : 0;
          
          const x = paddingLeft + idx * (barWidth + spacing) + spacing / 2;
          
          const successY = height - paddingBottom - successHeight;
          const failureY = successY - failureHeight;
          
          const labelDate = item.date.substring(5);
          
          return (
            <g key={idx} className="bar-group">
              {item.successes > 0 && (
                <rect 
                  x={x} 
                  y={successY} 
                  width={barWidth} 
                  height={successHeight} 
                  fill="url(#successGradient)" 
                  rx="3"
                  className="bar"
                >
                  <title>{`成功: ${item.successes}`}</title>
                </rect>
              )}
              {item.failures > 0 && (
                <rect 
                  x={x} 
                  y={failureY} 
                  width={barWidth} 
                  height={failureHeight} 
                  fill="url(#failGradient)" 
                  rx="3"
                  className="bar"
                >
                  <title>{`失败: ${item.failures}`}</title>
                </rect>
              )}
              <text 
                x={x + barWidth / 2} 
                y={height - 8} 
                textAnchor="middle" 
                className="axis-label"
                style={{ fontSize: '9px' }}
              >
                {labelDate}
              </text>
            </g>
          );
        })}
        
        <defs>
          <linearGradient id="successGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#22c55e" />
            <stop offset="100%" stopColor="#10b981" />
          </linearGradient>
          <linearGradient id="failGradient" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#ef4444" stopOpacity="0.8" />
            <stop offset="100%" stopColor="#ef4444" stopOpacity="0.6" />
          </linearGradient>
        </defs>
      </svg>
    );
  };

  const getDonutGradient = () => {
    const dist = analyticsData?.platform_distribution || [];
    const total = dist.reduce((acc: number, cur: any) => acc + cur.count, 0);
    if (total === 0) return "rgba(255,255,255,0.06)";
    const colors: Record<string, string> = {
      xhs: "#FF2442",
      douyin: "#FE2C55",
      bilibili: "#00A1D6",
      weibo: "#DF2029",
      zhihu: "#0084FF",
      toutiao: "#E43C3F",
      baijiahao: "#2B58F9"
    };
    let currentPercent = 0;
    const segments = dist.map((item: any) => {
      const start = currentPercent;
      const percent = (item.count / total) * 100;
      currentPercent += percent;
      const color = colors[item.platform_id] || "#7c3aed";
      return `${color} ${start}% ${currentPercent}%`;
    });
    return `conic-gradient(${segments.join(", ")})`;
  };

  const getDaysInMonth = (year: number, month: number) => {
    return new Date(year, month + 1, 0).getDate();
  };

  const getFirstWeekdayOfMonth = (year: number, month: number) => {
    return new Date(year, month, 1).getDay();
  };

  const getCalendarCells = () => {
    const daysInMonth = getDaysInMonth(currentYear, currentMonth);
    const firstWeekday = getFirstWeekdayOfMonth(currentYear, currentMonth);
    const cells: Array<{ date: Date; isCurrentMonth: boolean; dayNumber: number }> = [];
    const prevMonth = currentMonth === 0 ? 11 : currentMonth - 1;
    const prevYear = currentMonth === 0 ? currentYear - 1 : currentYear;
    const daysInPrevMonth = getDaysInMonth(prevYear, prevMonth);
    
    for (let i = firstWeekday - 1; i >= 0; i--) {
      cells.push({
        date: new Date(prevYear, prevMonth, daysInPrevMonth - i),
        isCurrentMonth: false,
        dayNumber: daysInPrevMonth - i
      });
    }
    for (let i = 1; i <= daysInMonth; i++) {
      cells.push({
        date: new Date(currentYear, currentMonth, i),
        isCurrentMonth: true,
        dayNumber: i
      });
    }
    const nextMonth = currentMonth === 11 ? 0 : currentMonth + 1;
    const nextYear = currentMonth === 11 ? currentYear + 1 : currentYear;
    const totalCells = cells.length;
    const remaining = totalCells <= 35 ? 35 - totalCells : 42 - totalCells;
    for (let i = 1; i <= remaining; i++) {
      cells.push({
        date: new Date(nextYear, nextMonth, i),
        isCurrentMonth: false,
        dayNumber: i
      });
    }
    return cells;
  };

  const getEventsForDate = (date: Date) => {
    const dateStr = date.toISOString().split("T")[0];
    const events: Array<{ id: string; title: string; type: "scheduled" | "success" | "failed"; time: string; platform: string; account: string }> = [];
    
    scheduledTasks.forEach(task => {
      if (task.scheduled_at) {
        const localTime = formatLocalTime(task.scheduled_at);
        if (localTime.startsWith(dateStr)) {
          events.push({
            id: task.id,
            title: task.draft_title,
            type: "scheduled",
            time: localTime.split(" ")[1]?.substring(0, 5) || "",
            platform: task.platform_id,
            account: task.account_name
          });
        }
      }
    });
    tasks.forEach(task => {
      const timeStr = task.completed_at || task.run_at;
      if (timeStr) {
        const localTime = formatLocalTime(timeStr);
        if (localTime.startsWith(dateStr)) {
          events.push({
            id: task.id,
            title: task.draft_title,
            type: task.status === "success" ? "success" : "failed",
            time: localTime.split(" ")[1]?.substring(0, 5) || "",
            platform: task.platform_id || "",
            account: task.account_name
          });
        }
      }
    });
    return events;
  };

  const handleQuickCreateCalendar = (date: Date, event?: React.MouseEvent) => {
    if (event) event.stopPropagation();
    const pad = (n: number) => n.toString().padStart(2, '0');
    const yyyy = date.getFullYear();
    const MM = pad(date.getMonth() + 1);
    const dd = pad(date.getDate());
    const now = new Date();
    const hh = pad(now.getHours());
    const mm = pad(now.getMinutes());
    
    setScheduledTime(`${yyyy}-${MM}-${dd}T${hh}:${mm}`);
    setIsScheduled(true);
    
    setActiveDraftId(null);
    setTitle("");
    setContent("");
    setTagsInput("");
    setMediaFilesInput("");
    setDraftCategory("");
    setSelectedAccounts([]);
    setEditorMode("new");
    setShowEditorModal(true);
  };

  const setQuickScheduledTime = (hoursOffset: number, fixedHour?: number) => {
    const now = new Date();
    if (fixedHour !== undefined) {
      now.setDate(now.getDate() + 1);
      now.setHours(fixedHour, 0, 0, 0);
    } else {
      now.setHours(now.getHours() + hoursOffset);
    }
    const pad = (n: number) => n.toString().padStart(2, '0');
    const yyyy = now.getFullYear();
    const MM = pad(now.getMonth() + 1);
    const dd = pad(now.getDate());
    const hh = pad(now.getHours());
    const mm = pad(now.getMinutes());
    setScheduledTime(`${yyyy}-${MM}-${dd}T${hh}:${mm}`);
    setIsScheduled(true);
  };

  const checkLicenseInfo = async () => {
    try {
      const tier = await invoke<string>("activate_license", { licenseKey: "" });
      setLicenseTier(tier);
    } catch (_) {
      setLicenseTier("free");
    }
  };

  const selectDraft = (draft: Draft) => {
    setActiveDraftId(draft.id);
    setTitle(draft.title);
    setContent(draft.content);
    setTagsInput(draft.tags.join(", "));
    setMediaFilesInput(draft.media_files.join(", "));
    setDraftCategory((draft as any).category || "");
    setSelectedAccounts([]);
    setIsScheduled(false);
    setScheduledTime("");
    setEditorMode("edit");
    setShowEditorModal(true);
  };

  const createNewDraft = () => {
    setActiveDraftId(null);
    setTitle("");
    setContent("");
    setTagsInput("");
    setMediaFilesInput("");
    setDraftCategory("");
    setSelectedAccounts([]);
    setIsScheduled(false);
    setScheduledTime("");
    setEditorMode("new");
    setShowEditorModal(true);
  };

  const handleDeleteDraft = (draftId: string, event: React.MouseEvent) => {
    event.stopPropagation();
    showConfirmDialog("删除草稿", "确定要删除这篇草稿吗？此操作不可撤销。", async () => {
      closeConfirmDialog();
      try {
        await invoke("delete_draft", { id: draftId });
        if (activeDraftId === draftId) {
          setActiveDraftId(null);
          setTitle("");
          setContent("");
          setTagsInput("");
          setMediaFilesInput("");
          setDraftCategory("");
          setShowEditorModal(false);
        }
        loadDrafts();
      } catch (e) {
        alert(`删除失败: ${e}`);
      }
    });
  };

  const handleSaveDraft = async () => {
    const tags = tagsInput.split(",").map(t => t.trim()).filter(Boolean);
    const media = mediaFilesInput.split(",").map(m => m.trim()).filter(Boolean);
    try {
      const savedId = await invoke<string>("save_draft", {
        id: activeDraftId,
        title,
        content,
        tags,
        mediaFiles: media,
        category: draftCategory
      });
      setActiveDraftId(savedId);
      loadDrafts();
      setShowEditorModal(false);
      return savedId;
    } catch (e) {
      alert(`保存失败: ${e}`);
      return null;
    }
  };

  const handlePublish = async () => {
    if (selectedAccounts.length === 0) {
      alert("请至少选择一个发布的账号渠道！");
      return;
    }

    // Perform platform validation checks
    const media = mediaFilesInput.split(",").map(m => m.trim()).filter(Boolean);
    const videos = media.filter(p => {
      const low = p.toLowerCase();
      return low.endsWith(".mp4") || low.endsWith(".mov") || low.endsWith(".webm") || low.endsWith(".avi") || low.endsWith(".flv") || low.endsWith(".mkv");
    });
    const images = media.filter(p => {
      const low = p.toLowerCase();
      return low.endsWith(".png") || low.endsWith(".jpg") || low.endsWith(".jpeg") || low.endsWith(".gif");
    });
    const tags = tagsInput.split(",").map(t => t.trim()).filter(Boolean);

    const hasWeibo = selectedAccounts.some(accId => {
      const acc = accounts.find(a => a.id === accId);
      return acc && acc.platform_id === "weibo";
    });
    const hasBilibili = selectedAccounts.some(accId => {
      const acc = accounts.find(a => a.id === accId);
      return acc && acc.platform_id === "bilibili";
    });
    const hasDouyin = selectedAccounts.some(accId => {
      const acc = accounts.find(a => a.id === accId);
      return acc && acc.platform_id === "douyin";
    });
    const hasZhihu = selectedAccounts.some(accId => {
      const acc = accounts.find(a => a.id === accId);
      return acc && acc.platform_id === "zhihu";
    });
    const hasToutiao = selectedAccounts.some(accId => {
      const acc = accounts.find(a => a.id === accId);
      return acc && acc.platform_id === "toutiao";
    });
    const hasBaijiahao = selectedAccounts.some(accId => {
      const acc = accounts.find(a => a.id === accId);
      return acc && acc.platform_id === "baijiahao";
    });

    // 1. Hard Blocks (alert and return)
    if (hasWeibo) {
      if (videos.length > 0 && images.length > 0) {
        alert("【微博发布校验失败】\n微博不支持图文与视频混排发布。请在本地素材中移除所有视频（只发图文），或移除所有图片（只发单个视频）。");
        return;
      }
    }
    if (hasBilibili) {
      if (videos.length > 0 && images.length > 0) {
        alert("【Bilibili发布校验失败】\nBilibili 不支持图文与视频混排发布。若发布视频，请在本地素材中移除所有图片；若发布动态图文，请移除所有视频。");
        return;
      }
    }
    if (hasDouyin) {
      if (videos.length > 0 && images.length > 0) {
        alert("【抖音发布校验失败】\n抖音不支持图文与视频混排发布。若发布视频，请移除所有图片；若发布图文，请移除所有视频。");
        return;
      }
    }
    if (hasZhihu) {
      if (videos.length > 0) {
        alert("【知乎发布校验失败】\n知乎想法发布仅支持纯文字或图文，暂不支持视频文件。请在本地素材中移除所有视频后再试。");
        return;
      }
    }
    if (hasToutiao) {
      if (videos.length > 0 && images.length > 0) {
        alert("【今日头条发布校验失败】\n今日头条不支持图文与视频混排发布。若发布视频，请在本地素材中移除所有图片；若发布微头条图文，请移除所有视频。");
        return;
      }
    }
    if (hasBaijiahao) {
      if (videos.length > 0) {
        alert("【百家号发布校验失败】\n百家号动态发布仅支持纯文字或图文，暂不支持视频文件。请在本地素材中移除所有视频后再试。");
        return;
      }
    }

    // 2. Aggregate warnings
    let warnings: string[] = [];

    if (hasWeibo) {
      if (images.length > 9) {
        warnings.push(`[微博] 普通博文最多支持 9 张图片，当前选择了 ${images.length} 张，发布时将被自动截断（只保留前 9 张）。`);
      }
      if (videos.length > 1) {
        warnings.push(`[微博] 最多支持 1 个视频，当前选择了 ${videos.length} 个，发布时将只上传第 1 个视频。`);
      }
      const totalLength = (title.trim() ? `【${title.trim()}】\n` : "") + content.trim();
      if (totalLength.length > 5000) {
        warnings.push(`[微博] 博文字数建议在 5000 字以内，当前总字数约 ${totalLength.length} 字，可能会发布失败或被截断。`);
      }
    }

    if (hasBilibili) {
      if (videos.length > 0) {
        // Video upload validation
        if (videos.length > 1) {
          warnings.push(`[Bilibili] 视频投稿仅支持单个视频文件，当前选择了 ${videos.length} 个，将只上传第 1 个视频。`);
        }
        if (title.trim().length > 80) {
          warnings.push(`[Bilibili] 视频标题限制 80 字以内，当前为 ${title.trim().length} 字，发布时将被自动截断。`);
        }
        if (content.trim().length > 2000) {
          warnings.push(`[Bilibili] 视频简介限制 2000 字以内，当前为 ${content.trim().length} 字，发布时将被自动截断。`);
        }
      } else {
        // Dynamic post validation
        if (images.length > 9) {
          warnings.push(`[Bilibili] 动态投稿最多支持 9 张图片，当前选择了 ${images.length} 张，发布时将被自动截断（只保留前 9 张）。`);
        }
        const totalLength = (title.trim() ? `【${title.trim()}】\n` : "") + content.trim();
        if (totalLength.length > 2333) {
          warnings.push(`[Bilibili] 动态正文限制 2333 字以内，当前为 ${totalLength.length} 字，发布时将被自动截断。`);
        }
      }
    }

    if (hasDouyin) {
      if (videos.length > 0) {
        if (videos.length > 1) {
          warnings.push(`[抖音] 视频投稿仅支持单个视频文件，当前选择了 ${videos.length} 个，将只上传第 1 个视频。`);
        }
      } else {
        if (images.length > 9) {
          warnings.push(`[抖音] 图文投稿最多支持 9 张图片，当前选择了 ${images.length} 张，发布时将被自动截断（只保留前 9 张）。`);
        }
      }
      const douyinText = (title.trim() ? `【${title.trim()}】\n` : "") + content.trim() + (tags.length > 0 ? " " + tags.map((t: string) => `#${t.trim()}`).join(" ") : "");
      if (douyinText.length > 300) {
        warnings.push(`[抖音] 文案（标题+正文+话题标签合并）限制 300 字以内，当前为 ${douyinText.length} 字，发布时将被自动截断。`);
      }
    }

    if (hasZhihu) {
      if (images.length > 9) {
        warnings.push(`[知乎] 想法最多支持 9 张图片，当前选择了 ${images.length} 张，发布时将被自动截断（只保留前 9 张）。`);
      }
      const totalLength = (title.trim() ? `【${title.trim()}】\n` : "") + content.trim();
      if (totalLength.length > 2000) {
        warnings.push(`[知乎] 想法限制 2000 字以内，当前总字数约 ${totalLength.length} 字，发布时将被自动截断。`);
      }
    }

    if (hasToutiao) {
      if (videos.length > 0) {
        if (videos.length > 1) {
          warnings.push(`[今日头条] 视频投稿仅支持单个视频文件，当前选择了 ${videos.length} 个，将只上传第 1 个视频。`);
        }
        if (title.trim().length > 30) {
          warnings.push(`[今日头条] 视频标题限制 30 字以内，当前为 ${title.trim().length} 字，发布时将被自动截断。`);
        }
        if (content.trim().length > 400) {
          warnings.push(`[今日头条] 视频简介/描述限制 400 字以内，当前为 ${content.trim().length} 字，发布时将被自动截断。`);
        }
      } else {
        if (images.length > 9) {
          warnings.push(`[今日头条] 微头条最多支持 9 张图片，当前选择了 ${images.length} 张，发布时将被自动截断（只保留前 9 张）。`);
        }
        const totalLength = (title.trim() ? `【${title.trim()}】\n` : "") + content.trim();
        if (totalLength.length > 2000) {
          warnings.push(`[今日头条] 微头条限制 2000 字以内，当前总字数约 ${totalLength.length} 字，发布时将被自动截断。`);
        }
      }
    }

    if (hasBaijiahao) {
      if (images.length > 9) {
        warnings.push(`[百家号] 动态最多支持 9 张图片，当前选择了 ${images.length} 张，发布时将被自动截断（只保留前 9 张）。`);
      }
      const totalLength = (title.trim() ? `【${title.trim()}】\n` : "") + content.trim();
      if (totalLength.length > 1000) {
        warnings.push(`[百家号] 动态限制 1000 字以内，当前总字数约 ${totalLength.length} 字，发布时将被自动截断。`);
      }
    }

    if (warnings.length > 0) {
      showConfirmDialog(
        "渠道发布规范提示",
        `检测到以下平台发布限制，是否继续发布？\n\n${warnings.join("\n")}`,
        () => {
          closeConfirmDialog();
          continuePublishFlow();
        }
      );
      return;
    }

    continuePublishFlow();
  };

  const continuePublishFlow = async () => {
    // Pro / Enterprise publishes directly (no license check restriction)
    executePublishQueue();
  };

  const executePublishQueue = async () => {
    const savedId = await handleSaveDraft();
    if (!savedId) return;

    try {
      const utcTime = isScheduled && scheduledTime ? convertLocalToUtcString(scheduledTime) : null;
      setLogConsoleLines((prev) => [
        ...prev,
        { 
          type: "system", 
          msg: utcTime 
            ? `[定时队列] 已安排稿件 "${title}" 在 ${formatLocalTime(utcTime)} 进行发布...` 
            : `[队列触发] 正在初始化稿件 "${title}" 的多账号顺序发布任务队列...` 
        }
      ]);
      await invoke("trigger_publish", {
        draftId: savedId,
        accountIds: selectedAccounts,
        scheduledAt: utcTime
      });
      loadTasks();
      setShowEditorModal(false);
      if (utcTime) {
        setWorkspaceSubTab("scheduled");
        setActiveTab("workspace");
      } else {
        setActiveTab("logs"); // Switch to Logs View to watch output
      }
    } catch (e) {
      alert(`发布调度失败: ${e}`);
    }
  };


  const handleModalActivation = async () => {
    if (!licenseKeyInput.trim()) {
      alert("请输入许可证密钥！");
      return;
    }
    setBindingStatus("正在验证许可证...");
    try {
      const tier = await invoke<string>("activate_license", { licenseKey: licenseKeyInput });
      setLicenseTier(tier);
      setBindingStatus("激活成功！");
      setShowLoginModal(false);
      
      // Auto-resume queue publishing now that client is verified Pro
      setTimeout(() => {
        executePublishQueue();
      }, 500);
    } catch (e) {
      setBindingStatus(`激活失败: ${e}`);
    }
  };

  const handleKeyringActivationView = async () => {
    if (!licenseKeyInput.trim()) {
      alert("请输入许可证密钥！");
      return;
    }
    setBindingStatus("验证中...");
    try {
      const tier = await invoke<string>("activate_license", { licenseKey: licenseKeyInput });
      setLicenseTier(tier);
      setBindingStatus("许可证激活成功！");
      checkLicenseInfo();
    } catch (e) {
      setBindingStatus(`激活失败: ${e}`);
    }
  };

  const handleStartAutomatedBinding = async () => {
    if (!cdpNickname.trim()) {
      alert("请输入自定义账号昵称/备注，方便后续识别该账号！");
      return;
    }

    setIsBinding(true);
    setBindingStatus("正在唤起 Google Chrome 调试浏览器...");

    try {
      // 1. Launch the Chrome debugger targeted at the platform's login page
      await invoke("start_chrome_debug", { platformId: cdpPlatform });
      setBindingStatus("Chrome 调试窗口已开启。请在浏览器中登录该平台的账号。");

      // 2. Clear any existing timer just in case
      if (pollingRef.current) clearInterval(pollingRef.current);

      // 3. Start background polling loop every 2 seconds
      pollingRef.current = setInterval(async () => {
        try {
          const res: any = await invoke("extract_cookie_via_cdp", { platformId: cdpPlatform });
          
          if (res.success && res.logged_in) {
            // Success! We found the cookies and confirmed they have logged in.
            if (pollingRef.current) {
              clearInterval(pollingRef.current);
              pollingRef.current = null;
            }
            
            setBindingStatus("检测到已登录！正在加密并存储 Cookie 数据...");
            
            let platformName = "小红书";
            if (cdpPlatform === "douyin") platformName = "抖音";
            if (cdpPlatform === "bilibili") platformName = "哔哩哔哩";
            if (cdpPlatform === "weibo") platformName = "微博";
            if (cdpPlatform === "zhihu") platformName = "知乎";
            if (cdpPlatform === "toutiao") platformName = "今日头条";
            if (cdpPlatform === "baijiahao") platformName = "百家号";

            await invoke("bind_account", {
              platformId: cdpPlatform,
              platformName,
              accountName: cdpNickname,
              cookieData: JSON.stringify(res.cookies, null, 2)
            });

            setBindingStatus("账号成功连接并加密保存！正在关闭窗口...");
            setCdpNickname("");
            loadAccounts();
            
            setTimeout(() => {
              setIsBinding(false);
              setShowAccountModal(false);
            }, 1500);
          } else {
            // Not logged in or error extracting cookies
            if (res.logged_in === false) {
              setBindingStatus("浏览器运行中：请在 Chrome 中完成扫码登录或密码登录...");
            } else {
              setBindingStatus("等待登录页面加载：请在浏览器中完成登录并保持页面打开...");
            }
          }
        } catch (err) {
          setBindingStatus(`连接失败，重试中... (${err})`);
        }
      }, 2000);
      
    } catch (e) {
      setBindingStatus(`浏览器启动失败: ${e}`);
      setIsBinding(false);
    }
  };

  const handleCancelBinding = () => {
    if (pollingRef.current) {
      clearInterval(pollingRef.current);
      pollingRef.current = null;
    }
    setIsBinding(false);
    setBindingStatus("已取消绑定。");
  };



  const handleDeleteAccount = (accountId: string, event: React.MouseEvent) => {
    event.stopPropagation();
    showConfirmDialog("删除账号", "确定要删除这个账号渠道吗？这也会删除与其相关的发布历史。此操作不可撤销。", async () => {
      closeConfirmDialog();
      try {
        await invoke("delete_account", { id: accountId });
        loadAccounts();
        loadTasks();
      } catch (e) {
        alert(`删除失败: ${e}`);
      }
    });
  };

  const toggleAccountSelection = (id: string) => {
    setSelectedAccounts(prev => 
      prev.includes(id) ? prev.filter(x => x !== id) : [...prev, id]
    );
  };

  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragOver(true);
  };

  const handleDragLeave = () => {
    setIsDragOver(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragOver(false);
  };

  const handleSelectMediaFiles = async () => {
    try {
      const selectedPaths = await invoke<string[]>("select_media_files");
      if (selectedPaths && selectedPaths.length > 0) {
        setMediaFilesInput((prev) => {
          const existing = prev.split(",")
            .map(p => p.trim())
            .filter(Boolean);
          const combined = [...existing, ...selectedPaths];
          return Array.from(new Set(combined)).join(", ");
        });
      }
    } catch (e) {
      alert(`选择文件失败: ${e}`);
    }
  };

  const removeMediaFile = (pathToRemove: string) => {
    const mediaFilesList = mediaFilesInput
      .split(",")
      .map(p => p.trim())
      .filter(Boolean);
    setMediaFilesInput(
      mediaFilesList
        .filter(p => p !== pathToRemove)
        .join(", ")
    );
  };

  return (
    <div className="app-container">
      {/* Sidebar Navigation */}
      <nav className="sidebar">
        <div className="logo-container">
          <div className="logo">ATE</div>
          <span className="logo-text">ATE Lite</span>
        </div>
        <div className="nav-items">
          <div 
            className={`nav-item ${activeTab === "workspace" ? "active" : ""}`}
            onClick={() => setActiveTab("workspace")}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M12 20h9M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/>
            </svg>
            <span>内容发布</span>
          </div>
          <div 
            className={`nav-item ${activeTab === "analytics" ? "active" : ""}`}
            onClick={() => setActiveTab("analytics")}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="20" x2="18" y2="10"/>
              <line x1="12" y1="20" x2="12" y2="4"/>
              <line x1="6" y1="20" x2="6" y2="14"/>
            </svg>
            <span>数据看板</span>
          </div>
          <div 
            className={`nav-item ${activeTab === "calendar" ? "active" : ""}`}
            onClick={() => setActiveTab("calendar")}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="3" y="4" width="18" height="18" rx="2" ry="2"/>
              <line x1="16" y1="2" x2="16" y2="6"/>
              <line x1="8" y1="2" x2="8" y2="6"/>
              <line x1="3" y1="10" x2="21" y2="10"/>
            </svg>
            <span>内容日历</span>
          </div>
          <div 
            className={`nav-item ${activeTab === "accounts" ? "active" : ""}`}
            onClick={() => setActiveTab("accounts")}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zm10-2h4m-2-2v4"/>
            </svg>
            <span>账号管理</span>
          </div>
          <div 
            className={`nav-item ${activeTab === "logs" ? "active" : ""}`}
            onClick={() => setActiveTab("logs")}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="2" y="3" width="20" height="14" rx="2" ry="2"/>
              <line x1="8" y1="21" x2="16" y2="21"/>
              <line x1="12" y1="17" x2="12" y2="21"/>
            </svg>
            <span>运行日志</span>
          </div>
          <div 
            className={`nav-item ${activeTab === "license" ? "active" : ""}`}
            onClick={() => setActiveTab("license")}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <rect x="3" y="11" width="18" height="11" rx="2" ry="2"/>
              <path d="M7 11V7a5 5 0 0 1 10 0v4"/>
            </svg>
            <span>商业授权</span>
          </div>
          <div 
            className="nav-item feedback-btn"
            onClick={() => {
              setFeedbackRating("😍");
              setFeedbackContent("");
              setFeedbackContact("");
              setFeedbackIncludeLogs(true);
              setFeedbackMessage(null);
              setShowFeedbackModal(true);
            }}
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>
            </svg>
            <span>意见反馈</span>
          </div>
        </div>
        <div className="nav-footer" style={{ display: "flex", flexDirection: "row", alignItems: "center", justifyContent: "space-between", padding: "0 10px" }}>
          <span style={{ fontSize: "11px", color: "var(--text-muted)" }}>服务就绪</span>
          <div className="status-dot online" title="MCPsse Service: Ready"></div>
        </div>
      </nav>

      {/* Main Viewport Content */}
      <main className="main-content">
        
        {/* VIEW 1: Workspace (Drafts & Sent tabs) */}
        {activeTab === "workspace" && (
          <div>
            <div className="view-header">
              <div>
                <h1 className="view-title">内容分发工作台</h1>
                <p className="view-subtitle">管理本地草稿箱及多平台分发历史，或创建新文案分发至绑定社媒。</p>
              </div>
              <button className="btn-primary" onClick={createNewDraft}>⚡ 新建稿件</button>
            </div>

            {/* Sub-tab Navigation */}
            <div className="tab-nav">
              <button 
                className={`tab-btn ${workspaceSubTab === "drafts" ? "active" : ""}`}
                onClick={() => setWorkspaceSubTab("drafts")}
              >
                📝 本地草稿箱 ({drafts.length})
              </button>
              <button 
                className={`tab-btn ${workspaceSubTab === "scheduled" ? "active" : ""}`}
                onClick={() => setWorkspaceSubTab("scheduled")}
              >
                ⏰ 定时队列 ({scheduledTasks.filter(t => t.status === "pending").length})
              </button>
              <button 
                className={`tab-btn ${workspaceSubTab === "sent" ? "active" : ""}`}
                onClick={() => setWorkspaceSubTab("sent")}
              >
                🚀 发布历史 ({tasks.length})
              </button>
            </div>

            {/* Sub-view 1.1: Drafts Grid */}
            {workspaceSubTab === "drafts" && (
              <div>
                <div className="drafts-toolbar">
                  <input 
                    type="text" 
                    className="drafts-search" 
                    placeholder="在标题和正文中搜索..." 
                    value={searchText}
                    onChange={(e) => setSearchText(e.target.value)}
                  />
                  <select 
                    className="drafts-filter-select" 
                    value={categoryFilter}
                    onChange={(e) => setCategoryFilter(e.target.value)}
                  >
                    <option value="all">📁 全部类别</option>
                    {getUniqueCategories().map(cat => (
                      <option key={cat} value={cat}>{cat}</option>
                    ))}
                  </select>
                  <select 
                    className="drafts-sort-select" 
                    value={sortBy}
                    onChange={(e) => setSortBy(e.target.value)}
                  >
                    <option value="updated_at_desc">🕒 最近更新</option>
                    <option value="updated_at_asc">🕒 最早更新</option>
                    <option value="created_at_desc">📅 最近创建</option>
                    <option value="created_at_asc">📅 最早创建</option>
                  </select>
                  <button 
                    className={`batch-mode-btn ${batchMode ? "active" : ""}`}
                    onClick={() => {
                      setBatchMode(!batchMode);
                      setSelectedDraftIds([]);
                    }}
                  >
                    {batchMode ? "取消选择" : "⚙️ 批量管理"}
                  </button>
                </div>

                {batchMode && (
                  <div className="batch-actions-bar">
                    <label className="batch-select-all">
                      <input 
                        type="checkbox" 
                        checked={selectedDraftIds.length === getFilteredDrafts().length && getFilteredDrafts().length > 0} 
                        onChange={(e) => {
                          if (e.target.checked) {
                            setSelectedDraftIds(getFilteredDrafts().map(d => d.id));
                          } else {
                            setSelectedDraftIds([]);
                          }
                        }}
                      />
                      <span>全选本页</span>
                    </label>
                    <button 
                      className="batch-action-btn delete" 
                      onClick={handleBatchDeleteDrafts}
                      disabled={selectedDraftIds.length === 0}
                    >
                      🗑️ 批量删除 ({selectedDraftIds.length})
                    </button>
                    <span className="batch-count">已选择 {selectedDraftIds.length} 项</span>
                    <button className="batch-exit-btn" onClick={() => { setBatchMode(false); setSelectedDraftIds([]); }}>退出模式</button>
                  </div>
                )}

                {getFilteredDrafts().length === 0 ? (
                  <div className="glass-card" style={{ padding: "60px 20px", textAlign: "center" }}>
                    <p style={{ color: "var(--text-secondary)", marginBottom: "16px" }}>未找到匹配的草稿，快去创作或调整筛选吧！</p>
                    <button className="btn-primary" onClick={createNewDraft}>+ 创作新稿件</button>
                  </div>
                ) : (
                  <div className="drafts-grid">
                    {getFilteredDrafts().map((d) => (
                      <div 
                        key={d.id} 
                        className={`glass-card draft-card ${selectedDraftIds.includes(d.id) ? "selected" : ""}`} 
                        onClick={() => {
                          if (batchMode) {
                            setSelectedDraftIds(prev => 
                              prev.includes(d.id) ? prev.filter(x => x !== d.id) : [...prev, d.id]
                            );
                          } else {
                            selectDraft(d);
                          }
                        }} 
                        style={{ cursor: "pointer", position: "relative", paddingLeft: batchMode ? "42px" : "20px" }}
                      >
                        {batchMode && (
                          <input 
                            type="checkbox" 
                            className="draft-card-checkbox"
                            checked={selectedDraftIds.includes(d.id)}
                            onChange={(e) => {
                              e.stopPropagation();
                              setSelectedDraftIds(prev => 
                                prev.includes(d.id) ? prev.filter(x => x !== d.id) : [...prev, d.id]
                              );
                            }}
                          />
                        )}
                        {!batchMode && (
                          <div className="draft-card-actions">
                            <button 
                              className="draft-action-btn" 
                              onClick={(e) => handleDuplicateDraft(d.id, e)}
                              title="复制稿件"
                            >
                              👥 复制
                            </button>
                            <button 
                              className="draft-action-btn" 
                              onClick={(e) => { e.stopPropagation(); selectDraft(d); }}
                              title="编辑"
                            >
                              ✏️ 编辑
                            </button>
                          </div>
                        )}
                        <div>
                          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "8px" }}>
                            <h4 style={{ fontSize: "15px", fontWeight: "700", whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis", maxWidth: "80%" }}>
                              {d.title || "未命名草稿"}
                            </h4>
                            {!batchMode && (
                              <button 
                                className="btn-danger" 
                                onClick={(e) => handleDeleteDraft(d.id, e)}
                                style={{ padding: "4px 8px", fontSize: "11px", height: "auto", borderRadius: "6px" }}
                              >
                                删除
                              </button>
                            )}
                          </div>
                          <p style={{ fontSize: "12px", color: "var(--text-secondary)", lineHeight: "1.5", overflow: "hidden", textOverflow: "ellipsis", display: "-webkit-box", WebkitLineClamp: 3, WebkitBoxOrient: "vertical" }}>
                            {d.content || "暂无正文内容..."}
                          </p>
                        </div>
                        <div className="draft-card-body">
                          <div style={{ display: 'flex', gap: '4px', flexWrap: 'wrap' }}>
                            {(d as any).category && (
                              <span className="tag-badge" style={{ background: "rgba(168, 85, 247, 0.15)", color: "#c084fc", borderColor: "rgba(168, 85, 247, 0.3)" }}>
                                📁 {(d as any).category}
                              </span>
                            )}
                            {d.tags.slice(0, 2).map(t => <span key={t} className="tag-badge">#{t}</span>)}
                          </div>
                          <div className="draft-card-meta" style={{ marginTop: "12px", borderTop: "1px solid var(--card-border)", paddingTop: "8px" }}>
                            <span>📁 {d.media_files.length} 个本地素材</span>
                            <span>🕒 {d.updated_at.split(" ")[0]}</span>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Sub-view 1.3: Scheduled Queue */}
            {workspaceSubTab === "scheduled" && (
              <div className="tasks-list">
                {scheduledTasks.filter(t => t.status === "pending").length === 0 ? (
                  <div className="glass-card" style={{ padding: "60px 20px", textAlign: "center", color: "var(--text-secondary)" }}>
                    暂无待执行的定时发布任务。
                  </div>
                ) : (
                  scheduledTasks.filter(t => t.status === "pending").map((task) => (
                    <div key={task.id} className="scheduled-task-card">
                      <div className="scheduled-task-info">
                        <div className="scheduled-task-title">{task.draft_title}</div>
                        <div className="scheduled-task-meta">
                          <span>发布渠道: <strong>{task.account_name}</strong> ({task.platform_name})</span>
                          <span style={{ marginLeft: "16px" }}>计划执行: {formatLocalTime(task.scheduled_at)}</span>
                        </div>
                      </div>
                      <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
                        <span className="scheduled-task-countdown">{getCountdownText(task.scheduled_at)}</span>
                        <button className="scheduled-task-cancel" onClick={() => handleCancelScheduledTask(task.id)}>取消定时</button>
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}

            {/* Sub-view 1.2: Sent History List */}
            {workspaceSubTab === "sent" && (
              <div className="tasks-list">
                {tasks.length === 0 ? (
                  <div className="glass-card" style={{ padding: "60px 20px", textAlign: "center", color: "var(--text-secondary)" }}>
                    暂无发布任务历史记录。
                  </div>
                ) : (
                  tasks.map((task) => (
                    <div key={task.id} className="task-card">
                      <div className="task-card-left">
                        <div className="task-card-title">{task.draft_title}</div>
                        <div className="task-card-meta">
                          <span>渠道账户: <strong>{task.account_name}</strong> ({task.platform_name})</span>
                          {task.completed_at && <span style={{ marginLeft: "16px" }}>发布时间: {formatLocalTime(task.completed_at)}</span>}
                        </div>
                        {task.error_message && (
                          <div style={{ color: "var(--error-color)", fontSize: "12px", marginTop: "4px", wordBreak: "break-all" }}>
                            错误提示: {task.error_message}
                          </div>
                        )}
                      </div>
                      <div className="task-card-right">
                        <span className={`status-badge ${task.status}`}>
                          {task.status === "success" ? "成功" : task.status === "failed" ? "失败" : task.status === "running" ? "发布中" : "等待中"}
                        </span>
                        {task.status === "success" && task.publish_url && (
                          <a 
                            href={task.publish_url} 
                            target="_blank" 
                            rel="noopener noreferrer" 
                            className="btn-secondary" 
                            style={{ padding: "6px 12px", fontSize: "12px", textDecoration: "none", height: "auto" }}
                          >
                            🔗 查看链接
                          </a>
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}
          </div>
        )}

        {/* VIEW 5: Analytics Dashboard */}
        {activeTab === "analytics" && (
          <div className="analytics-container">
            <div className="analytics-header">
              <div>
                <h1 className="view-title">多渠道发布数据看板</h1>
                <p className="view-subtitle">统计并展示当前系统下所有绑定的社交媒体账号的发布成效、耗时和趋势。</p>
              </div>
              <div style={{ display: 'flex', gap: '12px' }}>
                <select 
                  className="drafts-filter-select"
                  value={analyticsPlatform}
                  onChange={(e) => setAnalyticsPlatform(e.target.value)}
                  style={{ background: 'rgba(255,255,255,0.05)', border: '1px solid rgba(255,255,255,0.1)' }}
                >
                  <option value="all">🌐 所有平台</option>
                  <option value="xhs">小红书</option>
                  <option value="douyin">抖音</option>
                  <option value="bilibili">哔哩哔哩</option>
                  <option value="weibo">微博</option>
                  <option value="zhihu">知乎</option>
                  <option value="toutiao">今日头条</option>
                  <option value="baijiahao">百家号</option>
                </select>
                <div className="time-filter">
                  <button 
                    className={`time-filter-btn ${analyticsDays === 7 ? "active" : ""}`}
                    onClick={() => setAnalyticsDays(7)}
                  >
                    近 7 天
                  </button>
                  <button 
                    className={`time-filter-btn ${analyticsDays === 30 ? "active" : ""}`}
                    onClick={() => setAnalyticsDays(30)}
                  >
                    近 30 天
                  </button>
                </div>
              </div>
            </div>

            {/* KPI Cards */}
            <div className="kpi-row">
              <div className="kpi-card">
                <div className="kpi-icon blue">📊</div>
                <div className="kpi-details">
                  <div className="kpi-value">{analyticsData?.kpi?.total_publishes || 0}</div>
                  <div className="kpi-label">累计分发队列任务</div>
                </div>
              </div>
              <div className="kpi-card">
                <div className="kpi-icon green">✅</div>
                <div className="kpi-details">
                  <div className="kpi-value">{analyticsData?.kpi?.success_count || 0}</div>
                  <div className="kpi-label">发布成功次数</div>
                </div>
              </div>
              <div className="kpi-card">
                <div className="kpi-icon orange">❌</div>
                <div className="kpi-details">
                  <div className="kpi-value">{analyticsData?.kpi?.fail_count || 0}</div>
                  <div className="kpi-label">发布失败次数</div>
                </div>
              </div>
              <div className="kpi-card">
                <div className="kpi-icon purple">🎯</div>
                <div className="kpi-details">
                  <div className="kpi-value">{analyticsData?.kpi?.success_rate || 0}%</div>
                  <div className="kpi-label">平均发布成功率</div>
                </div>
              </div>
            </div>

            {/* Charts Row */}
            <div className="chart-row">
              {/* Daily Trend */}
              <div className="chart-card">
                <h3>📅 发布执行趋势图 (每日成功 vs 失败数)</h3>
                <div style={{ height: '220px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                  {renderTrendChart()}
                </div>
              </div>

              {/* Platform Dist */}
              <div className="chart-card">
                <h3>🌐 分发平台成功量分布</h3>
                <div className="donut-chart-container" style={{ marginTop: '20px' }}>
                  <div className="donut-chart" style={{ background: getDonutGradient() }}>
                    <div className="donut-center">
                      <span className="donut-center-value">{analyticsData?.kpi?.success_count || 0}</span>
                      <span className="donut-center-label">成功数</span>
                    </div>
                  </div>
                  <div className="chart-legend" style={{ flex: 1 }}>
                    {(analyticsData?.platform_distribution || []).length === 0 ? (
                      <div style={{ fontSize: '12px', color: 'var(--text-muted)' }}>暂无数据</div>
                    ) : (
                      analyticsData.platform_distribution.map((item: any) => {
                        const colors: Record<string, string> = {
                          xhs: "#FF2442",
                          douyin: "#FE2C55",
                          bilibili: "#00A1D6",
                          weibo: "#DF2029",
                          zhihu: "#0084FF",
                          toutiao: "#E43C3F",
                          baijiahao: "#2B58F9"
                        };
                        return (
                          <div key={item.platform_id} className="legend-item">
                            <span className="legend-dot" style={{ backgroundColor: colors[item.platform_id] || '#7c3aed' }}></span>
                            <span>{item.platform_name}</span>
                            <span className="legend-count">{item.count} 次</span>
                          </div>
                        );
                      })
                    )}
                  </div>
                </div>
              </div>
            </div>

            {/* Stats Table */}
            <div className="stats-table-container">
              <h3>📋 最近 20 条任务历史详情</h3>
              <div style={{ maxHeight: '300px', overflowY: 'auto' }}>
                {(!analyticsData?.recent_tasks || analyticsData.recent_tasks.length === 0) ? (
                  <div style={{ padding: '30px', textAlign: 'center', color: 'var(--text-muted)' }}>暂无最新任务数据</div>
                ) : (
                  <table className="stats-table">
                    <thead>
                      <tr>
                        <th>文案标题</th>
                        <th>账号备注</th>
                        <th>分发平台</th>
                        <th>执行状态</th>
                        <th>完成时间</th>
                        <th>发布地址</th>
                      </tr>
                    </thead>
                    <tbody>
                      {analyticsData.recent_tasks.map((t: any) => (
                        <tr key={t.id}>
                          <td style={{ fontWeight: 600 }}>{t.draft_title}</td>
                          <td>{t.account_name}</td>
                          <td>{t.platform_name}</td>
                          <td>
                            <span className={`status-dot ${t.status === 'success' ? 'success' : 'failed'}`}>
                              {t.status === 'success' ? '成功' : '失败'}
                            </span>
                          </td>
                          <td>{formatLocalTime(t.completed_at || t.run_at)}</td>
                          <td>
                            {t.publish_url ? (
                              <a href={t.publish_url} target="_blank" rel="noopener noreferrer" className="table-link">打开链接 🔗</a>
                            ) : (
                              <span style={{ color: 'var(--text-muted)', fontSize: '11px' }}>{t.error_message || '无'}</span>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </div>
          </div>
        )}

        {/* VIEW 6: Content Calendar */}
        {activeTab === "calendar" && (
          <div className="calendar-container">
            <div className="analytics-header">
              <div>
                <h1 className="view-title">内容排期日历</h1>
                <p className="view-subtitle">通过月历网格，直观追踪定时计划与发布记录，支持日期点击快捷预约排期排班。</p>
              </div>
            </div>

            <div className="calendar-layout">
              {/* Calendar Grid */}
              <div className="calendar-main">
                <div className="calendar-header">
                  <div className="calendar-nav">
                    <button 
                      className="calendar-nav-btn" 
                      onClick={() => {
                        if (currentMonth === 0) {
                          setCurrentMonth(11);
                          setCurrentYear(currentYear - 1);
                        } else {
                          setCurrentMonth(currentMonth - 1);
                        }
                      }}
                    >
                      ◀ 上月
                    </button>
                    <span className="calendar-month-label">{currentYear} 年 {currentMonth + 1} 月</span>
                    <button 
                      className="calendar-nav-btn" 
                      onClick={() => {
                        if (currentMonth === 11) {
                          setCurrentMonth(0);
                          setCurrentYear(currentYear + 1);
                        } else {
                          setCurrentMonth(currentMonth + 1);
                        }
                      }}
                    >
                      下月 ▶
                    </button>
                    <button 
                      className="calendar-nav-btn" 
                      onClick={() => {
                        setCurrentYear(new Date().getFullYear());
                        setCurrentMonth(new Date().getMonth());
                        setSelectedCalendarDate(new Date());
                      }}
                    >
                      今天
                    </button>
                  </div>
                </div>

                <div className="calendar-weekdays">
                  {["周日", "周一", "周二", "周三", "周四", "周五", "周六"].map(day => (
                    <div key={day} className="calendar-weekday">{day}</div>
                  ))}
                </div>

                <div className="calendar-grid">
                  {getCalendarCells().map((cell, idx) => {
                    const isToday = cell.date.toDateString() === new Date().toDateString();
                    const isSelected = selectedCalendarDate && cell.date.toDateString() === selectedCalendarDate.toDateString();
                    const dayEvents = getEventsForDate(cell.date);
                    
                    return (
                      <div 
                        key={idx} 
                        className={`calendar-cell ${cell.isCurrentMonth ? "" : "other-month"} ${isToday ? "today" : ""} ${isSelected ? "selected" : ""}`}
                        onClick={() => setSelectedCalendarDate(cell.date)}
                      >
                        <div className="calendar-day-number">{cell.dayNumber}</div>
                        <div className="calendar-events">
                          {dayEvents.slice(0, 3).map((ev, eIdx) => (
                            <div key={eIdx} className={`calendar-event ${ev.type}`}>
                              [{ev.time}] {ev.title}
                            </div>
                          ))}
                          {dayEvents.length > 3 && (
                            <div className="calendar-event-more">还有 {dayEvents.length - 3} 项...</div>
                          )}
                        </div>
                        <button 
                          className="calendar-cell-add" 
                          onClick={(e) => handleQuickCreateCalendar(cell.date, e)}
                          title="在此日期预约发布"
                        >
                          +
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Selected Day details sidebar panel */}
              {selectedCalendarDate && (
                <div className="calendar-detail-panel">
                  <h3>📅 {selectedCalendarDate.getFullYear()}年{selectedCalendarDate.getMonth() + 1}月{selectedCalendarDate.getDate()}日 排期详情</h3>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                    {getEventsForDate(selectedCalendarDate).length === 0 ? (
                      <div className="calendar-empty-day">
                        当天没有任何已发布的历史任务或预约定时任务。
                      </div>
                    ) : (
                      getEventsForDate(selectedCalendarDate).map((ev) => (
                        <div key={ev.id} className="calendar-detail-event">
                          <div className="calendar-detail-event-title" style={{ fontWeight: 600 }}>{ev.title}</div>
                          <div className="calendar-detail-event-meta">
                            <span>时间: <strong>{ev.time}</strong></span>
                            <span>渠道: <strong>{ev.account}</strong></span>
                          </div>
                          <div className="calendar-detail-event-meta">
                            <span>类型: </span>
                            <span className={`status-badge ${ev.type}`} style={{ padding: '2px 6px', fontSize: '10px' }}>
                              {ev.type === "scheduled" ? "⏰ 待发布" : ev.type === "success" ? "✅ 已成功" : "❌ 失败"}
                            </span>
                          </div>
                          {ev.type === "scheduled" && (
                            <div className="calendar-detail-event-actions">
                              <button 
                                className="scheduled-task-cancel" 
                                style={{ margin: 0, padding: '4px 8px', fontSize: '11px' }}
                                onClick={() => handleCancelScheduledTask(ev.id)}
                              >
                                取消定时任务
                              </button>
                            </div>
                          )}
                        </div>
                      ))
                    )}
                    <button 
                      className="btn-primary" 
                      onClick={(e) => handleQuickCreateCalendar(selectedCalendarDate, e)}
                      style={{ marginTop: '10px', width: '100%' }}
                    >
                      ➕ 预约今日排期
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>
        )}

        {/* VIEW 2: Social Media Accounts */}
        {activeTab === "accounts" && (
          <div>
            <div className="view-header">
              <div>
                <h1 className="view-title">本地社媒账号管理</h1>
                <p className="view-subtitle">使用调试版 Chrome (CDP Port 9222) 登录对应平台，加密同步 Cookies 态到本地存储。</p>
              </div>
              <button className="btn-primary" onClick={() => { setBindingStatus(""); setShowAccountModal(true); }}>⚡ 连接新账号</button>
            </div>

            {accounts.length === 0 ? (
              <div className="glass-card" style={{ padding: "60px 20px", textAlign: "center" }}>
                <p style={{ color: "var(--text-secondary)", marginBottom: "16px" }}>暂无已连接的渠道账号。请在上方连接新账号。</p>
                <button className="btn-primary" onClick={() => { setBindingStatus(""); setShowAccountModal(true); }}>连接您的第一个账号</button>
              </div>
            ) : (
              <div className="accounts-grid">
                {accounts.map((acc) => (
                  <div key={acc.id} className="glass-card account-card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 0 }}>
                    <div className="account-info">
                      <div className="account-avatar" style={{ background: `${PLATFORM_ICONS[acc.platform_id]?.color || 'rgba(255,255,255,0.05)'}15` }}>
                        <PlatformIcon platformId={acc.platform_id} size={22} />
                      </div>
                      <div>
                        <div style={{ fontSize: "14px", fontWeight: "600" }}>{acc.account_name}</div>
                        <div style={{ fontSize: "11px", color: "var(--text-secondary)", marginTop: "2px" }}>{acc.platform_name}</div>
                      </div>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                      <span style={{ fontSize: "12px", color: acc.status === 1 ? "var(--success-color)" : "var(--text-muted)", marginRight: "12px" }}>
                        {acc.status === 1 ? "● 已绑定" : "○ 已失效"}
                      </span>
                      <button 
                        className="btn-danger" 
                        onClick={(e) => handleDeleteAccount(acc.id, e)}
                        style={{ padding: "6px 12px", fontSize: "11px", height: "auto", borderRadius: "6px" }}
                      >
                        删除
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* VIEW 3: Log Terminal Monitor */}
        {activeTab === "logs" && (
          <div>
            <div className="view-header">
              <div>
                <h1 className="view-title">自动化执行日志监控</h1>
                <p className="view-subtitle">监测正在进行中的自动化进程，实时获取 Python Sidecar 侧车通过 CDP 调试协议操控浏览器的日志。</p>
              </div>
            </div>

            <div className="glass-card">
              <h3 style={{ fontSize: "15px", fontWeight: "700", marginBottom: "16px" }}>控制台输出 (Console Output)</h3>
              <div className="log-console">
                {logConsoleLines.map((line, idx) => (
                  <div key={idx} className={`log-line ${line.type}`}>
                    {line.msg}
                  </div>
                ))}
                <div ref={consoleBottomRef} />
              </div>
            </div>
          </div>
        )}

        {/* VIEW 4: Subscription & Keyring Setting */}
        {activeTab === "license" && (
          <div>
            <div className="view-header">
              <div>
                <h1 className="view-title">商业化授权与设置</h1>
                <p className="view-subtitle">查看当前的会员订阅级别，激活与绑定 Pro / Enterprise 许可证 Key。</p>
              </div>
            </div>

            <div className="glass-card" style={{ maxWidth: "600px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: "1px solid var(--card-border)", paddingBottom: "16px", marginBottom: "20px" }}>
                <div>
                  <div style={{ fontSize: "13px", color: "var(--text-secondary)" }}>当前服务等级</div>
                  <div style={{ fontSize: "22px", fontWeight: "800", color: licenseTier === "free" ? "var(--text-muted)" : "var(--accent-purple)", marginTop: "4px" }}>
                    {licenseTier === "free" ? "免费公测版 (Free)" : licenseTier === "pro" ? "专业版 (Pro Member)" : "企业授权版 (Enterprise)"}
                  </div>
                </div>
                <div style={{ background: "rgba(255,255,255,0.03)", padding: "8px 12px", borderRadius: "8px", border: "1px solid var(--card-border)", fontSize: "12px" }}>
                  有效期: {licenseExpiry}
                </div>
              </div>

              <div className="form-group">
                <label className="form-label">激活许可证 Key</label>
                <div style={{ display: "flex", gap: "12px" }}>
                  <input 
                    type="text" 
                    className="input-text" 
                    placeholder="输入您的许可证激活 Key (例如: AP-PRO-XXXXX)"
                    value={licenseKeyInput}
                    onChange={(e) => setLicenseKeyInput(e.target.value)}
                  />
                  <button className="btn-primary" onClick={handleKeyringActivationView}>验证并激活</button>
                </div>
              </div>

              {bindingStatus && (
                <div style={{ 
                  marginTop: "16px", 
                  padding: "12px", 
                  borderRadius: "8px", 
                  background: "rgba(255, 255, 255, 0.03)", 
                  fontSize: "12px",
                  color: "var(--accent-blue)" 
                }}>
                  {bindingStatus}
                </div>
              )}

              <div style={{ background: "rgba(255, 255, 255, 0.01)", border: "1px solid var(--card-border)", borderRadius: "10px", padding: "16px", marginTop: "24px" }}>
                <h4 style={{ fontSize: "13px", fontWeight: "700", marginBottom: "8px" }}>版本功能说明：</h4>
                <ul style={{ fontSize: "12px", color: "var(--text-secondary)", paddingLeft: "20px", lineHeight: "1.8" }}>
                  <li><strong>免费版 (Free)</strong>：每天限制 3 次成功发布；最多绑定 2 个渠道账号；仅限基础自媒体平台。</li>
                  <li><strong>专业版 (Pro)</strong>：每天可发布 50 次；支持绑定无限个账号；支持全部社交媒体，支持本地 MCP SSE 智能体控制及多账号批量顺序队列发布。单个授权支持激活 3 台设备。</li>
                </ul>
              </div>
            </div>
          </div>
        )}
      </main>

      {/* DEDICATED DRAFT EDITOR MODAL (Requirement 3: Editor Modal overlay) */}
      {showEditorModal && (
        <div className="editor-modal-overlay">
          <div className="editor-modal-content">
            <div className="editor-modal-header">
              <h2 className="editor-modal-title">{editorMode === "new" ? "创作新稿件" : "编辑本地草稿"}</h2>
              <button className="editor-modal-close" onClick={() => setShowEditorModal(false)}>×</button>
            </div>
            
            <div className="editor-modal-body">
              <div className="form-group">
                <label className="form-label">稿件标题</label>
                <input 
                  type="text" 
                  className="input-text" 
                  placeholder="输入自媒体标题..." 
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label">稿件正文</label>
                <textarea 
                  className="input-textarea" 
                  placeholder="在此撰写您的正文，支持小红书/微博格式话题自动加粗..."
                  value={content}
                  onChange={(e) => setContent(e.target.value)}
                  style={{ minHeight: "150px" }}
                />
              </div>

              <div className="form-group">
                <label className="form-label">标签话题 (用逗号隔开)</label>
                <input 
                  type="text" 
                  className="input-text" 
                  placeholder="例如: 独立开发, 科技, AI自动化" 
                  value={tagsInput}
                  onChange={(e) => setTagsInput(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label">稿件分类</label>
                <input 
                  type="text" 
                  className="input-text" 
                  placeholder="例如: 科技, 生活, 工作, 随笔" 
                  value={draftCategory}
                  onChange={(e) => setDraftCategory(e.target.value)}
                />
              </div>

              <div className="form-group">
                <label className="form-label">本地素材 (支持拖拽图片/视频文件至下方区域)</label>
                
                <div 
                  className={`drag-drop-zone ${isDragOver ? "drag-over" : ""}`}
                  onDragOver={handleDragOver}
                  onDragLeave={handleDragLeave}
                  onDrop={handleDrop}
                  onClick={handleSelectMediaFiles}
                  style={{
                    border: isDragOver ? "2px dashed var(--accent-purple)" : "2px dashed rgba(124, 58, 237, 0.4)",
                    borderRadius: "12px",
                    padding: "24px 16px",
                    textAlign: "center",
                    background: isDragOver ? "rgba(124, 58, 237, 0.08)" : "rgba(0, 0, 0, 0.15)",
                    cursor: "pointer",
                    transition: "all 0.3s ease",
                    marginBottom: "12px"
                  }}
                >
                  <div style={{ display: "flex", flexDirection: "column", alignItems: "center", pointerEvents: "none" }}>
                    <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" style={{ color: "var(--accent-purple)", marginBottom: "8px" }}>
                      <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M17 8l-5-5-5 5M12 3v12"/>
                    </svg>
                    <span style={{ fontSize: "13px", fontWeight: "600", color: "var(--text-primary)" }}>
                      将图片/视频文件拖拽到此处，或点击浏览选择
                    </span>
                    <span style={{ fontSize: "11px", color: "var(--text-muted)", marginTop: "4px" }}>
                      支持多选选择与拖入，自动提取本地绝对路径
                    </span>
                  </div>
                </div>

                {/* File list preview */}
                {(() => {
                  const list = mediaFilesInput.split(",").map(p => p.trim()).filter(Boolean);
                  if (list.length === 0) return null;
                  return (
                    <div style={{ display: "flex", flexDirection: "column", gap: "8px", marginBottom: "16px" }}>
                      {list.map((path, idx) => {
                        const filename = path.split(/[/\\]/).pop() || path;
                        const isVideo = path.toLowerCase().endsWith(".mp4") || path.toLowerCase().endsWith(".mov") || path.toLowerCase().endsWith(".webm");
                        return (
                          <div key={idx} style={{ display: "flex", alignItems: "center", justifyContent: "space-between", background: "rgba(255,255,255,0.02)", border: "1px solid var(--card-border)", borderRadius: "8px", padding: "8px 12px", fontSize: "12px" }}>
                            <div style={{ display: "flex", alignItems: "center", gap: "8px", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap", maxWidth: "80%" }}>
                              <span>{isVideo ? "🎥" : "🖼️"}</span>
                              <span title={path} style={{ overflow: "hidden", textOverflow: "ellipsis" }}>{filename}</span>
                            </div>
                            <button 
                              className="btn-danger" 
                              onClick={() => removeMediaFile(path)}
                              style={{ padding: "2px 8px", fontSize: "10px", height: "auto", borderRadius: "4px", border: "none" }}
                            >
                              移除
                            </button>
                          </div>
                        );
                      })}
                    </div>
                  );
                })()}

                <label className="form-label" style={{ fontSize: "11px", marginBottom: "4px" }}>手动编辑或粘贴素材路径（用逗号隔开）：</label>
                <input 
                  type="text" 
                  className="input-text" 
                  placeholder="例如: /Users/tommy/video.mp4" 
                  value={mediaFilesInput}
                  onChange={(e) => setMediaFilesInput(e.target.value)}
                  style={{ fontSize: "12px", padding: "8px 12px" }}
                />
              </div>

              <div className="form-group" style={{ borderTop: "1px solid var(--card-border)", paddingTop: "16px" }}>
                <div className="schedule-toggle">
                  <label>
                    <input 
                      type="checkbox" 
                      checked={isScheduled} 
                      onChange={(e) => {
                        setIsScheduled(e.target.checked);
                        if (e.target.checked && !scheduledTime) {
                          setQuickScheduledTime(1);
                        }
                      }}
                    />
                    ⏱️ 开启定时发布任务排期
                  </label>
                </div>
                
                {isScheduled && (
                  <div className="schedule-picker">
                    <input 
                      type="datetime-local" 
                      value={scheduledTime}
                      onChange={(e) => setScheduledTime(e.target.value)}
                    />
                    <div className="quick-time-buttons">
                      <button className="quick-time-btn" onClick={() => setQuickScheduledTime(1)}>+1 小时</button>
                      <button className="quick-time-btn" onClick={() => setQuickScheduledTime(2)}>+2 小时</button>
                      <button className="quick-time-btn" onClick={() => setQuickScheduledTime(4)}>+4 小时</button>
                      <button className="quick-time-btn" onClick={() => setQuickScheduledTime(0, 10)}>明天上午 10点</button>
                      <button className="quick-time-btn" onClick={() => setQuickScheduledTime(0, 15)}>明天下午 3点</button>
                    </div>
                  </div>
                )}
              </div>

              <div className="form-group" style={{ borderTop: "1px solid var(--card-border)", paddingTop: "20px" }}>
                <label className="form-label">发布渠道账户列表 (支持多选并行分发)</label>
                {accounts.length === 0 ? (
                  <p style={{ fontSize: "12px", color: "var(--text-muted)" }}>
                    暂未绑定任何本地账号，请关闭窗口并跳转至「账号管理」进行绑定。
                  </p>
                ) : (
                  <div className="account-selector-grid">
                    {accounts.map((acc) => (
                      <div 
                        key={acc.id}
                        className={`account-selector-item ${selectedAccounts.includes(acc.id) ? "selected" : ""}`}
                        onClick={() => toggleAccountSelection(acc.id)}
                      >
                        <input 
                          type="checkbox" 
                          checked={selectedAccounts.includes(acc.id)} 
                          readOnly 
                          style={{ accentColor: "var(--accent-purple)" }}
                        />
                        <PlatformIcon platformId={acc.platform_id} size={18} />
                        <div>
                          <div style={{ fontSize: "13px", fontWeight: "600" }}>{acc.account_name}</div>
                          <div style={{ fontSize: "11px", color: "var(--text-secondary)" }}>{acc.platform_name}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>

            <div className="editor-modal-footer">
              <button className="btn-secondary" onClick={() => setShowEditorModal(false)}>取消</button>
              <button className="btn-secondary" onClick={handleSaveDraft}>💾 保存草稿</button>
              <button className="btn-primary" onClick={handlePublish}>🚀 一键多平台发布</button>
            </div>
          </div>
        </div>
      )}

      {/* LAZY LOGIN / KEY ACTIVATION MODAL */}
      {showLoginModal && (
        <div className="modal-overlay">
          <div className="modal-content">
            <div className="modal-icon">🔒</div>
            <h3 className="modal-title">需要商业授权</h3>
            <p className="modal-desc">
              批量发布及多平台发布需要专业版 (Pro) 以上许可证授权。
              我们已将您当前的编辑内容<strong>安全暂存至本地草稿箱</strong>，请输入您的许可证 Key 以恢复任务发送。
            </p>
            
            <div className="form-group" style={{ textAlign: "left" }}>
              <label className="form-label">许可证 Key</label>
              <input 
                type="text" 
                className="input-text" 
                placeholder="请输入 AP-PRO- 或 AP-ENT- 授权码" 
                value={licenseKeyInput}
                onChange={(e) => setLicenseKeyInput(e.target.value)}
              />
            </div>

            {bindingStatus && (
              <div style={{ fontSize: "12px", color: "var(--error-color)", marginBottom: "16px" }}>
                {bindingStatus}
              </div>
            )}

            <div style={{ display: "flex", gap: "12px", justifyContent: "center" }}>
              <button className="btn-secondary" onClick={() => setShowLoginModal(false)}>取消</button>
              <button className="btn-primary" onClick={handleModalActivation}>验证并恢复发送</button>
            </div>
            
            <p style={{ fontSize: "11px", color: "var(--text-muted)", marginTop: "20px" }}>
              * 提示：如果是本地开发调试，输入任意以 `AP-PRO-` 开头的 Key 即可直接激活。
            </p>
          </div>
        </div>
      )}

      {/* DEDICATED ADD ACCOUNT MODAL */}
      {showAccountModal && (
        <div className="editor-modal-overlay">
          <div className="editor-modal-content" style={{ maxWidth: "500px", maxHeight: "550px" }}>
            <div className="editor-modal-header">
              <h2 className="editor-modal-title">绑定社交平台账号</h2>
              <button className="editor-modal-close" onClick={() => { handleCancelBinding(); setShowAccountModal(false); }}>×</button>
            </div>
            
            <div className="editor-modal-body" style={{ display: "flex", flexDirection: "column", justifyContent: "center" }}>
              {!isBinding ? (
                <>
                  <div className="form-group">
                    <label className="form-label">1. 选择目标社交平台</label>
                    <div style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                      <div style={{ width: "40px", height: "40px", borderRadius: "10px", background: `${PLATFORM_ICONS[cdpPlatform]?.color || '#7c3aed'}15`, display: "flex", alignItems: "center", justifyContent: "center", flexShrink: 0, border: `1px solid ${PLATFORM_ICONS[cdpPlatform]?.color || '#7c3aed'}30` }}>
                        <PlatformIcon platformId={cdpPlatform} size={22} />
                      </div>
                      <select 
                        className="input-text" 
                        value={cdpPlatform} 
                        onChange={(e) => setCdpPlatform(e.target.value)}
                        style={{ background: "rgba(0,0,0,0.2)", height: "46px", flex: 1 }}
                      >
                        <option value="xhs">小红书 (Xiaohongshu)</option>
                        <option value="douyin">抖音 (Douyin)</option>
                        <option value="bilibili">哔哩哔哩 (Bilibili)</option>
                        <option value="weibo">微博 (Weibo)</option>
                        <option value="zhihu">知乎 (Zhihu)</option>
                        <option value="toutiao">今日头条 (Toutiao)</option>
                        <option value="baijiahao">百家号 (Baijiahao)</option>
                      </select>
                    </div>
                  </div>

                  <div className="form-group">
                    <label className="form-label">2. 设定本地账号备注/昵称</label>
                    <input 
                      type="text" 
                      className="input-text" 
                      placeholder="例如：主账号、备用账号A" 
                      value={cdpNickname}
                      onChange={(e) => setCdpNickname(e.target.value)}
                      style={{ height: "46px" }}
                    />
                  </div>

                  <div style={{ marginTop: "16px", padding: "16px", borderRadius: "10px", background: "rgba(255,255,255,0.02)", border: "1px solid var(--card-border)", fontSize: "12px", color: "var(--text-secondary)", lineHeight: "1.6" }}>
                    💡 <strong>绑定原理说明</strong>：点击下方“去浏览器登录并绑定”按钮，系统会自动拉起专用 Chrome 窗口。你只需在该窗口中完成登录，系统将在后台自动捕获凭证并保存。
                  </div>
                </>
              ) : (
                <div style={{ textAlign: "center", padding: "30px 10px" }}>
                  <div className="status-dot running" style={{ width: "24px", height: "24px", marginBottom: "20px" }}></div>
                  <h3 style={{ fontSize: "16px", fontWeight: "700", marginBottom: "12px" }}>正在自动绑定中...</h3>
                  <div style={{ 
                    padding: "16px", 
                    borderRadius: "10px", 
                    background: "rgba(124, 58, 237, 0.05)", 
                    border: "1px solid rgba(124, 58, 237, 0.15)",
                    fontSize: "13px",
                    color: "var(--accent-blue)",
                    lineHeight: "1.6" 
                  }}>
                    {bindingStatus}
                  </div>
                  <p style={{ fontSize: "12px", color: "var(--text-muted)", marginTop: "20px" }}>
                    提示：请确保不要关闭新打开的 Chrome 浏览器窗口，直到系统提示绑定成功。
                  </p>
                </div>
              )}
            </div>

            <div className="editor-modal-footer">
              {!isBinding ? (
                <>
                  <button className="btn-secondary" onClick={() => setShowAccountModal(false)}>取消</button>
                  <button className="btn-primary" onClick={handleStartAutomatedBinding}>🚀 去浏览器登录并绑定</button>
                </>
              ) : (
                <button className="btn-danger" onClick={handleCancelBinding}>🛑 取消并退出绑定</button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* USER FEEDBACK MODAL */}
      {showFeedbackModal && (
        <div className="editor-modal-overlay">
          <div className="editor-modal-content" style={{ maxWidth: "480px", maxHeight: "620px" }}>
            <div className="editor-modal-header">
              <h2 className="editor-modal-title">💬 意见反馈与吐槽</h2>
              <button className="editor-modal-close" onClick={() => setShowFeedbackModal(false)}>×</button>
            </div>
            
            <form onSubmit={handleFeedbackSubmit}>
              <div className="editor-modal-body" style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
                
                {/* Emoji Rating */}
                <div className="form-group">
                  <label className="form-label" style={{ marginBottom: "8px" }}>您对当前版本的体验感觉如何？</label>
                  <div className="emoji-selector" style={{ display: "flex", justifyContent: "space-between", background: "rgba(255,255,255,0.03)", padding: "10px 16px", borderRadius: "12px", border: "1px solid var(--card-border)" }}>
                    {["😍", "🙂", "😐", "🙁", "😡"].map((emoji) => (
                      <button
                        key={emoji}
                        type="button"
                        className={`emoji-btn ${feedbackRating === emoji ? "active" : ""}`}
                        onClick={() => setFeedbackRating(emoji)}
                        style={{
                          fontSize: "28px",
                          background: "none",
                          border: "none",
                          cursor: "pointer",
                          transition: "transform 0.2s, filter 0.2s",
                          padding: "6px",
                          borderRadius: "50%",
                          filter: feedbackRating === emoji ? "none" : "grayscale(30%) opacity(60%)",
                          transform: feedbackRating === emoji ? "scale(1.2)" : "scale(1)",
                        }}
                      >
                        {emoji}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Content */}
                <div className="form-group">
                  <label className="form-label">反馈或吐槽内容 <span style={{ color: "var(--error-color)" }}>*</span></label>
                  <textarea
                    className="input-text"
                    placeholder="请输入您的反馈、吐槽或遇到的 Bug，我们会在第一时间跟进处理..."
                    value={feedbackContent}
                    onChange={(e) => setFeedbackContent(e.target.value)}
                    required
                    rows={5}
                    style={{
                      width: "100%",
                      minHeight: "120px",
                      resize: "vertical",
                      fontFamily: "inherit",
                      background: "rgba(0, 0, 0, 0.2)",
                      border: "1px solid var(--card-border)",
                      borderRadius: "8px",
                      color: "#fff",
                      padding: "10px"
                    }}
                  />
                </div>

                {/* Contact */}
                <div className="form-group">
                  <label className="form-label">联系方式 (选填)</label>
                  <input
                    type="text"
                    className="input-text"
                    placeholder="留下邮箱、微信或手机号，方便我们与您取得联系"
                    value={feedbackContact}
                    onChange={(e) => setFeedbackContact(e.target.value)}
                    style={{ height: "40px" }}
                  />
                </div>

                {/* Include Logs */}
                <div className="schedule-toggle" style={{ padding: "4px 0" }}>
                  <label style={{ display: "flex", alignItems: "center", gap: "8px", cursor: "pointer", color: "var(--text-secondary)" }}>
                    <input
                      type="checkbox"
                      checked={feedbackIncludeLogs}
                      onChange={(e) => setFeedbackIncludeLogs(e.target.checked)}
                      style={{ width: "16px", height: "16px", accentColor: "#7c3aed" }}
                    />
                    <span>附带系统诊断日志 (推荐，包含当前运行栈及报错信息)</span>
                  </label>
                </div>

                {/* Message display */}
                {feedbackMessage && (
                  <div style={{
                    padding: "10px 14px",
                    borderRadius: "8px",
                    fontSize: "13px",
                    backgroundColor: feedbackMessage.type === "success" ? "rgba(16, 185, 129, 0.15)" : "rgba(239, 68, 68, 0.15)",
                    border: feedbackMessage.type === "success" ? "1px solid rgba(16, 185, 129, 0.3)" : "1px solid rgba(239, 68, 68, 0.3)",
                    color: feedbackMessage.type === "success" ? "#34d399" : "#f87171"
                  }}>
                    {feedbackMessage.text}
                  </div>
                )}

              </div>

              <div className="editor-modal-footer" style={{ marginTop: "16px" }}>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => setShowFeedbackModal(false)}
                  disabled={feedbackSubmitting}
                >
                  取消
                </button>
                <button
                  type="submit"
                  className="btn-primary"
                  disabled={feedbackSubmitting}
                  style={{ display: "flex", alignItems: "center", gap: "6px" }}
                >
                  {feedbackSubmitting ? (
                    <>
                      <div className="status-dot running" style={{ width: "12px", height: "12px", margin: "0" }}></div>
                      <span>提交中...</span>
                    </>
                  ) : (
                    <span>🚀 提交反馈</span>
                  )}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* CUSTOM CONFIRM MODAL (replaces browser confirm() which is blocked in Tauri webview) */}
      {confirmModal.visible && (
        <div className="modal-overlay">
          <div className="modal-content" style={{ maxWidth: "420px" }}>
            <div className="modal-icon">⚠️</div>
            <h3 className="modal-title">{confirmModal.title}</h3>
            <p className="modal-desc">{confirmModal.message}</p>
            <div style={{ display: "flex", gap: "12px", justifyContent: "center", marginTop: "20px" }}>
              <button className="btn-secondary" onClick={closeConfirmDialog}>取消</button>
              <button className="btn-danger" onClick={confirmModal.onConfirm}>确认删除</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
