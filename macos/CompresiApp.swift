import AppKit
import Foundation

// MARK: - Media & Effort Choices

enum MediaChoice: Int, CaseIterable {
    case pictures = 0
    case pdf = 1
    case audio = 2
    case video = 3
    case both = 4

    var title: String {
        switch self {
        case .pictures: return "Pictures"
        case .pdf: return "PDF"
        case .audio: return "Audio"
        case .video: return "Video"
        case .both: return "All (Pictures + PDF + Audio + Video)"
        }
    }

    var cliValue: String {
        switch self {
        case .pictures: return "images"
        case .pdf: return "pdf"
        case .audio: return "audio"
        case .video: return "video"
        case .both: return "auto"
        }
    }

    var hasAudio: Bool {
        self == .audio || self == .both
    }

    var hasVideo: Bool {
        self == .video || self == .both
    }
}

enum VideoBaseResolution: Int, CaseIterable {
    case psp = 0
    case p480 = 1
    case p720 = 2

    var title: String {
        switch self {
        case .psp: return "PSP (480x272)"
        case .p480: return "480p"
        case .p720: return "720p"
        }
    }

    var aspectOptions: [(title: String, cliKey: String, dims: String)] {
        switch self {
        case .psp:
            return [("Fixed (480x272)", "psp", "480 x 272 px")]
        case .p480:
            return [
                ("Widescreen 16:9 (854x480)", "480pw", "854 x 480 px"),
                ("Standard 4:3 (640x480)", "480p", "640 x 480 px"),
                ("NTSC DVD (720x480)", "480pd", "720 x 480 px"),
            ]
        case .p720:
            return [
                ("Widescreen 16:9 (1280x720)", "720pw", "1280 x 720 px"),
                ("Standard 4:3 (960x720)", "720p", "960 x 720 px"),
            ]
        }
    }
}

struct VideoOptions: Codable {
    let resolutionKey: String
    let preset: String
    let crf: Int
    let cpus: Int
    let workers: Int
    let audioBitrate: String
    let maxPartMinutes: Int
    let scaleMode: String
    let profile: String
    let burnSubtitles: Bool
    let recursive: Bool
    let overwrite: Bool

    static func defaultCPUs() -> Int {
        let cores = ProcessInfo.processInfo.processorCount
        if cores >= 10 { return 8 }
        if cores >= 6 { return 4 }
        if cores >= 3 { return 2 }
        return 1
    }

    static var defaults: VideoOptions {
        let cpus = defaultCPUs()
        return VideoOptions(
            resolutionKey: "psp",
            preset: "slow",
            crf: 24,
            cpus: cpus,
            workers: min(2, cpus),
            audioBitrate: "128k",
            maxPartMinutes: 120,
            scaleMode: "pad",
            profile: "auto",
            burnSubtitles: true,
            recursive: true,
            overwrite: false
        )
    }

    var threadsPerWorker: Int {
        max(1, cpus / max(1, workers))
    }
}

enum EffortChoice: Int, CaseIterable {
    case fast = 0
    case normal = 1
    case max = 2

    var title: String {
        switch self {
        case .fast: return "Fast"
        case .normal: return "Normal"
        case .max: return "Max"
        }
    }

    var cliValue: String {
        switch self {
        case .fast: return "fast"
        case .normal: return "normal"
        case .max: return "max"
        }
    }
}

// MARK: - Persistent Paused Task State

struct PausedTask: Codable {
    let inputPaths: [String]
    let nextIndex: Int
    let customOutputPath: String?
    let effectiveOutputPath: String
    let mediaRaw: Int
    let effortRaw: Int
    let videoOptions: VideoOptions?
    let useHeuristic: Bool
    let forceMusic: Bool?
    let pausedAt: Date
    let completedCount: Int
    let failureCount: Int
}

enum PausedTaskStore {
    private static var fileURL: URL {
        let base = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
            ?? URL(fileURLWithPath: NSHomeDirectory()).appendingPathComponent("Library/Application Support")
        let dir = base.appendingPathComponent("Compresi", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir.appendingPathComponent("paused_task.json")
    }

    static func save(_ task: PausedTask) {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        encoder.dateEncodingStrategy = .iso8601
        if let data = try? encoder.encode(task) {
            try? data.write(to: fileURL, options: .atomic)
        }
    }

    static func load() -> PausedTask? {
        guard let data = try? Data(contentsOf: fileURL) else { return nil }
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .iso8601
        return try? decoder.decode(PausedTask.self, from: data)
    }

    static func clear() {
        try? FileManager.default.removeItem(at: fileURL)
    }
}

// MARK: - Drag-and-Drop Container View

final class DropContainerView: NSView {
    var onDropURLs: (([URL]) -> Void)?
    private var isDragTargeted = false {
        didSet { needsDisplay = true }
    }

    override init(frame frameRect: NSRect) {
        super.init(frame: frameRect)
        registerForDraggedTypes([.fileURL])
    }

    required init?(coder: NSCoder) {
        super.init(coder: coder)
        registerForDraggedTypes([.fileURL])
    }

    override func draggingEntered(_ sender: NSDraggingInfo) -> NSDragOperation {
        guard sender.draggingPasteboard.canReadObject(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) else {
            return []
        }
        isDragTargeted = true
        return .copy
    }

    override func draggingExited(_ sender: NSDraggingInfo?) {
        isDragTargeted = false
    }

    override func performDragOperation(_ sender: NSDraggingInfo) -> Bool {
        isDragTargeted = false
        guard let urls = sender.draggingPasteboard.readObjects(
            forClasses: [NSURL.self],
            options: [.urlReadingFileURLsOnly: true]
        ) as? [URL], !urls.isEmpty else {
            return false
        }
        onDropURLs?(urls)
        return true
    }

    override func draw(_ dirtyRect: NSRect) {
        super.draw(dirtyRect)
        if isDragTargeted {
            NSColor.controlAccentColor.withAlphaComponent(0.12).setFill()
            dirtyRect.fill()
            let border = NSBezierPath(roundedRect: bounds.insetBy(dx: 3, dy: 3), xRadius: 8, yRadius: 8)
            border.lineWidth = 2
            NSColor.controlAccentColor.setStroke()
            border.stroke()
        }
    }
}

// MARK: - Subprocess Runner

final class ShellRunner {
    private var activeProcess: Process?
    private let lock = NSLock()
    private static let ansiRegex = try? NSRegularExpression(pattern: "\\u{001B}\\[[0-9;?]*[A-Za-z]", options: [])

    static func stripANSI(_ text: String) -> String {
        guard let regex = ansiRegex else { return text }
        let range = NSRange(text.startIndex..<text.endIndex, in: text)
        return regex.stringByReplacingMatches(in: text, options: [], range: range, withTemplate: "")
    }

    private static let loginShellPaths: [String] = {
        let shell = ProcessInfo.processInfo.environment["SHELL"] ?? "/bin/zsh"
        let proc = Process()
        proc.executableURL = URL(fileURLWithPath: shell)
        proc.arguments = ["-lc", "printf %s \"$PATH\""]
        proc.standardInput = FileHandle.nullDevice
        let pipe = Pipe()
        proc.standardOutput = pipe
        proc.standardError = FileHandle.nullDevice
        do {
            try proc.run()
        } catch {
            return []
        }
        let deadline = Date().addingTimeInterval(2.0)
        while proc.isRunning && Date() < deadline {
            Thread.sleep(forTimeInterval: 0.02)
        }
        if proc.isRunning {
            proc.terminate()
            return []
        }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        guard let raw = String(data: data, encoding: .utf8) else { return [] }
        return raw.split(separator: ":").map(String.init).filter { !$0.isEmpty }
    }()

    static func augmentedEnvironment() -> [String: String] {
        var env = ProcessInfo.processInfo.environment
        let home = NSHomeDirectory()
        let extraPaths = [
            "\(home)/homebrew/opt/ffmpeg-full/bin",
            "/opt/homebrew/opt/ffmpeg-full/bin",
            "/usr/local/opt/ffmpeg-full/bin",
            "\(home)/homebrew/bin",
            "\(home)/homebrew/sbin",
            "/opt/homebrew/bin",
            "/opt/homebrew/sbin",
            "/usr/local/bin",
            "/usr/local/sbin",
            "/opt/local/bin",
            "\(home)/.local/bin",
            "\(home)/.cargo/bin",
            "\(home)/bin",
        ]
        let existing = env["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin"
        let combined = extraPaths + loginShellPaths + existing.split(separator: ":").map(String.init)
        var seen = Set<String>()
        let deduped = combined.filter { !$0.isEmpty && seen.insert($0).inserted }
        env["PATH"] = deduped.joined(separator: ":")
        env["PYTHONUNBUFFERED"] = "1"
        env["NO_COLOR"] = "1"
        env["TERM"] = "dumb"
        return env
    }

    func run(
        executablePath: String,
        arguments: [String],
        workingDirectory: URL,
        onOutput: @escaping (String) -> Void,
        onFinish: @escaping (Int32) -> Void
    ) {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            let process = Process()
            process.executableURL = URL(fileURLWithPath: executablePath)
            process.arguments = arguments
            process.currentDirectoryURL = workingDirectory
            process.environment = Self.augmentedEnvironment()

            let pipe = Pipe()
            process.standardOutput = pipe
            process.standardError = pipe
            process.standardInput = FileHandle.nullDevice

            let reader = pipe.fileHandleForReading
            reader.readabilityHandler = { handle in
                let data = handle.availableData
                guard !data.isEmpty else { return }
                if let text = String(data: data, encoding: .utf8) ?? String(data: data, encoding: .isoLatin1) {
                    let clean = Self.stripANSI(text)
                    DispatchQueue.main.async { onOutput(clean) }
                }
            }

            self?.lock.lock()
            self?.activeProcess = process
            self?.lock.unlock()

            do {
                try process.run()
                process.waitUntilExit()
            } catch {
                reader.readabilityHandler = nil
                self?.clearActive()
                DispatchQueue.main.async {
                    onOutput("Failed to launch \(executablePath): \(error.localizedDescription)\n")
                    onFinish(-1)
                }
                return
            }

            reader.readabilityHandler = nil
            let remaining = reader.readDataToEndOfFile()
            if !remaining.isEmpty,
               let text = String(data: remaining, encoding: .utf8) ?? String(data: remaining, encoding: .isoLatin1) {
                let clean = Self.stripANSI(text)
                DispatchQueue.main.async { onOutput(clean) }
            }

            let status = process.terminationStatus
            self?.clearActive()
            DispatchQueue.main.async { onFinish(status) }
        }
    }

    func cancel() {
        lock.lock()
        let proc = activeProcess
        lock.unlock()
        guard let proc, proc.isRunning else { return }
        proc.terminate()
    }

    private func clearActive() {
        lock.lock()
        activeProcess = nil
        lock.unlock()
    }
}

// MARK: - Main Window Controller

final class CompresiWindowController: NSWindowController, NSWindowDelegate {
    private let mediaPopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let effortPopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let heuristicCheckbox = NSButton(checkboxWithTitle: "Offline gate (heuristic)", target: nil, action: nil)
    private let forceMusicCheckbox = NSButton(checkboxWithTitle: "Force all audio", target: nil, action: nil)

    // Expandable Video Options (original convertpsp controls) shown when Video / All is selected
    private let videoOptionsBox = NSBox()
    private let videoResBasePopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let videoAspectPopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let videoFinalResLabel = NSTextField(labelWithString: "")
    private let videoPresetPopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let videoCrfPopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let videoCpusPopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let videoWorkersPopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let videoAudioBitratePopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let videoAutoSplitPopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let videoScaleModePopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let videoProfilePopup = NSPopUpButton(frame: .zero, pullsDown: false)
    private let videoBurnSubsCheckbox = NSButton(checkboxWithTitle: "Burn English subtitles", target: nil, action: nil)
    private let videoRecursiveCheckbox = NSButton(checkboxWithTitle: "Include subfolders", target: nil, action: nil)
    private let videoOverwriteCheckbox = NSButton(checkboxWithTitle: "Overwrite existing files", target: nil, action: nil)
    private var videoPanelExpanded = false

    private static let videoPresets = [
        "veryfast", "faster", "fast", "medium", "slow", "slower", "veryslow",
    ]
    private static let videoCrfValues = Array(16...32)
    private static let videoCpuValues = [1, 2, 4, 8]
    private static let videoWorkerValues = [1, 2, 3, 4]
    private static let videoAudioBitrates = ["96k", "128k", "160k", "192k"]
    private static let videoSplitMinutes = [0, 30, 60, 90, 120, 150, 180, 240]
    private static let videoScaleModes = ["pad", "crop", "stretch"]
    private static let videoProfiles = ["auto", "main", "baseline"]

    private let inputSummaryView = NSTextView()
    private let selectInputButton = NSButton(title: "Select…", target: nil, action: nil)
    private let clearInputButton = NSButton(title: "Clear", target: nil, action: nil)

    private let outputField = NSTextField(string: "")
    private let chooseOutputButton = NSButton(title: "Choose…", target: nil, action: nil)
    private let clearOutputButton = NSButton(title: "Clear", target: nil, action: nil)

    private let debugButton = NSButton(title: "Debug", target: nil, action: nil)
    private let openOutputButton = NSButton(title: "Open Output", target: nil, action: nil)
    private let pauseResumeButton = NSButton(title: "Pause", target: nil, action: nil)
    private let stopButton = NSButton(title: "Stop", target: nil, action: nil)
    private let runButton = NSButton(title: "Run", target: nil, action: nil)

    private let spinner = NSProgressIndicator()
    private let statusLabel = NSTextField(labelWithString: "Ready")
    private let clearLogButton = NSButton(title: "Clear Logs", target: nil, action: nil)

    // Tabbed log views: Running, Normal, Failures
    private let logTabs = NSTabView()
    private let runningTabItem = NSTabViewItem(identifier: "running")
    private let normalTabItem = NSTabViewItem(identifier: "normal")
    private let failuresTabItem = NSTabViewItem(identifier: "failures")
    private let runningLogView = NSTextView()
    private let normalLogView = NSTextView()
    private let failuresLogView = NSTextView()

    // Live process & pause/resume tracking state
    private let runner = ShellRunner()
    private var inputURLs: [URL] = []
    private var outputURL: URL?
    private var lastRunOutputURL: URL?
    private var isRunning = false
    private var isCompressionTask = false
    private var isCancelled = false
    private var isPausing = false

    private var activeQueueInputs: [URL] = []
    private var activeQueueIndex = 0
    private var activeQueueBaseOut: URL?
    private var activeQueueMedia: MediaChoice = .pictures
    private var activeQueueEffort: EffortChoice = .normal
    private var activeQueueVideoOpts: VideoOptions = .defaults
    private var activeQueueUseHeuristic = false
    private var activeQueueForceMusic = false
    private var savedPausedTask: PausedTask?

    private var lineBuffer = ""
    private var activeTaskTitle = ""
    private var activeCommandSummary = ""
    private var activeStage = ""
    private var activeItems: [String] = []
    private var activeItemIsPlaceholder = false
    private var processedSubfiles: [String] = []
    private var completedCount = 0
    private var failureCount = 0
    private var capturingFailureBlock = false
    private var runStartDate: Date?
    private var elapsedTimer: Timer?
    private var lastRunSummaryLine = ""
    private var runLogFileURL: URL?

    private static let timeFormatter: DateFormatter = {
        let df = DateFormatter()
        df.dateFormat = "HH:mm:ss"
        return df
    }()

    private static let pausedDateFormatter: DateFormatter = {
        let df = DateFormatter()
        df.dateStyle = .short
        df.timeStyle = .short
        return df
    }()

    init() {
        let window = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 580, height: 530),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        window.title = "Compresi"
        window.minSize = NSSize(width: 500, height: 430)
        window.center()

        super.init(window: window)
        window.delegate = self
        setupUI(in: window)
        restorePausedTaskIfPresent()
        refreshRunningView()
        updateTabTitles()
        updateUIState()
    }

    required init?(coder: NSCoder) {
        fatalError("init(coder:) has not been implemented")
    }

    private func makeLogScrollView(for textView: NSTextView) -> NSScrollView {
        let scroll = NSScrollView(frame: NSRect(x: 0, y: 0, width: 520, height: 220))
        scroll.hasVerticalScroller = true
        scroll.borderType = .bezelBorder
        scroll.translatesAutoresizingMaskIntoConstraints = true
        scroll.autoresizingMask = [.width, .height]

        textView.frame = NSRect(x: 0, y: 0, width: 520, height: 220)
        textView.minSize = NSSize(width: 0, height: 180)
        textView.maxSize = NSSize(width: CGFloat.greatestFiniteMagnitude, height: CGFloat.greatestFiniteMagnitude)
        textView.isVerticallyResizable = true
        textView.isHorizontallyResizable = false
        textView.autoresizingMask = [.width]
        textView.textContainer?.containerSize = NSSize(width: 520, height: CGFloat.greatestFiniteMagnitude)
        textView.textContainer?.widthTracksTextView = true

        textView.isEditable = false
        textView.isSelectable = true
        textView.font = NSFont.monospacedSystemFont(ofSize: 11, weight: .regular)
        textView.textColor = .textColor
        textView.backgroundColor = .textBackgroundColor
        textView.textContainerInset = NSSize(width: 6, height: 6)
        scroll.documentView = textView
        return scroll
    }

    private func setupUI(in window: NSWindow) {
        let root = DropContainerView(frame: window.contentRect(forFrameRect: window.frame))
        root.onDropURLs = { [weak self] urls in
            self?.setInputs(urls)
        }
        window.contentView = root

        // Media row
        let mediaLabel = makeFieldLabel("Media:")
        for choice in MediaChoice.allCases {
            mediaPopup.addItem(withTitle: choice.title)
        }
        mediaPopup.target = self
        mediaPopup.action = #selector(mediaChanged)
        mediaPopup.setContentHuggingPriority(.defaultLow, for: .horizontal)

        let mediaRow = NSStackView(views: [mediaLabel, mediaPopup])
        mediaRow.orientation = .horizontal
        mediaRow.alignment = .centerY
        mediaRow.spacing = 8

        // Options row (Effort + Offline heuristic audio gate)
        let effortLabel = makeFieldLabel("Effort:")
        for choice in EffortChoice.allCases {
            effortPopup.addItem(withTitle: choice.title)
        }
        effortPopup.selectItem(at: EffortChoice.normal.rawValue)
        effortPopup.widthAnchor.constraint(equalToConstant: 100).isActive = true
        effortPopup.toolTip = "Fast / Normal (1 MB images, 150 DPI PDF, 128 kbps MP3) / Max (300 KB images, 110 DPI PDF, 64 kbps MP3)"

        heuristicCheckbox.state = .off
        heuristicCheckbox.font = NSFont.systemFont(ofSize: 12)
        heuristicCheckbox.toolTip = "Use torch-free heuristic music gate (--classifier heuristic) — no model download or internet needed"

        forceMusicCheckbox.state = .off
        forceMusicCheckbox.font = NSFont.systemFont(ofSize: 12)
        forceMusicCheckbox.toolTip = "Compress all audio including speech, podcasts, and voice memos (--force-music)"

        let optionsSpacer = NSView()
        optionsSpacer.setContentHuggingPriority(.defaultLow, for: .horizontal)

        let optionsRow = NSStackView(views: [effortLabel, effortPopup, heuristicCheckbox, forceMusicCheckbox, optionsSpacer])
        optionsRow.orientation = .horizontal
        optionsRow.alignment = .centerY
        optionsRow.spacing = 10

        // Expandable Video Options panel (original convertpsp controls)
        buildVideoOptionsBox()

        // Input row
        let inputLabel = makeFieldLabel("Input:")
        let inputScroll = NSScrollView()
        inputScroll.hasVerticalScroller = true
        inputScroll.borderType = .bezelBorder
        inputScroll.drawsBackground = true
        inputScroll.translatesAutoresizingMaskIntoConstraints = false
        inputScroll.heightAnchor.constraint(equalToConstant: 60).isActive = true

        inputSummaryView.isEditable = false
        inputSummaryView.isSelectable = true
        inputSummaryView.drawsBackground = true
        inputSummaryView.backgroundColor = .textBackgroundColor
        inputSummaryView.font = NSFont.systemFont(ofSize: 12)
        inputSummaryView.textContainerInset = NSSize(width: 4, height: 4)
        inputSummaryView.autoresizingMask = [.width]
        inputScroll.documentView = inputSummaryView

        selectInputButton.target = self
        selectInputButton.action = #selector(selectInputs)
        selectInputButton.bezelStyle = .rounded
        selectInputButton.toolTip = "Select 1 file, multiple files, or a folder"

        clearInputButton.target = self
        clearInputButton.action = #selector(clearInputs)
        clearInputButton.bezelStyle = .rounded

        let inputButtons = NSStackView(views: [selectInputButton, clearInputButton])
        inputButtons.orientation = .vertical
        inputButtons.alignment = .trailing
        inputButtons.spacing = 6
        selectInputButton.widthAnchor.constraint(equalToConstant: 78).isActive = true
        clearInputButton.widthAnchor.constraint(equalToConstant: 78).isActive = true

        let inputRow = NSStackView(views: [inputLabel, inputScroll, inputButtons])
        inputRow.orientation = .horizontal
        inputRow.alignment = .top
        inputRow.spacing = 8

        // Output row
        let outputLabel = makeFieldLabel("Output:")
        outputField.isEditable = false
        outputField.isSelectable = true
        outputField.lineBreakMode = .byTruncatingMiddle
        outputField.font = NSFont.systemFont(ofSize: 12)

        chooseOutputButton.target = self
        chooseOutputButton.action = #selector(chooseOutput)
        chooseOutputButton.bezelStyle = .rounded
        chooseOutputButton.widthAnchor.constraint(equalToConstant: 78).isActive = true

        clearOutputButton.target = self
        clearOutputButton.action = #selector(clearOutput)
        clearOutputButton.bezelStyle = .rounded
        clearOutputButton.widthAnchor.constraint(equalToConstant: 58).isActive = true

        let outputRow = NSStackView(views: [outputLabel, outputField, chooseOutputButton, clearOutputButton])
        outputRow.orientation = .horizontal
        outputRow.alignment = .centerY
        outputRow.spacing = 6

        // Action row
        debugButton.target = self
        debugButton.action = #selector(runDebug)
        debugButton.bezelStyle = .rounded
        debugButton.toolTip = "Run build.sh and test.sh"

        openOutputButton.target = self
        openOutputButton.action = #selector(openOutputFolder)
        openOutputButton.bezelStyle = .rounded

        pauseResumeButton.target = self
        pauseResumeButton.action = #selector(togglePauseOrResume)
        pauseResumeButton.bezelStyle = .rounded
        pauseResumeButton.toolTip = "Pause the current task (saved to disk) or resume a paused task"

        stopButton.target = self
        stopButton.action = #selector(stopCurrentTask)
        stopButton.bezelStyle = .rounded

        runButton.target = self
        runButton.action = #selector(runCompression)
        runButton.bezelStyle = .rounded
        runButton.keyEquivalent = "\r"

        let spacer = NSView()
        spacer.setContentHuggingPriority(.defaultLow, for: .horizontal)

        let actionRow = NSStackView(views: [debugButton, openOutputButton, spacer, pauseResumeButton, stopButton, runButton])
        actionRow.orientation = .horizontal
        actionRow.alignment = .centerY
        actionRow.spacing = 8

        // Status row
        spinner.style = .spinning
        spinner.controlSize = .small
        spinner.isDisplayedWhenStopped = false

        statusLabel.font = NSFont.systemFont(ofSize: 12, weight: .medium)
        statusLabel.textColor = .secondaryLabelColor
        statusLabel.lineBreakMode = .byTruncatingTail
        statusLabel.setContentCompressionResistancePriority(.defaultLow, for: .horizontal)

        clearLogButton.target = self
        clearLogButton.action = #selector(clearLog)
        clearLogButton.bezelStyle = .inline
        clearLogButton.font = NSFont.systemFont(ofSize: 11)

        let statusSpacer = NSView()
        statusSpacer.setContentHuggingPriority(.defaultLow, for: .horizontal)

        let statusRow = NSStackView(views: [spinner, statusLabel, statusSpacer, clearLogButton])
        statusRow.orientation = .horizontal
        statusRow.alignment = .centerY
        statusRow.spacing = 6

        // Tabbed log area: Running | Normal | Failures
        logTabs.tabViewType = .topTabsBezelBorder
        logTabs.controlSize = .small
        logTabs.font = NSFont.systemFont(ofSize: 11, weight: .medium)
        logTabs.translatesAutoresizingMaskIntoConstraints = false

        runningTabItem.label = "Running (0)"
        runningTabItem.view = makeLogScrollView(for: runningLogView)

        normalTabItem.label = "Normal (0)"
        normalTabItem.view = makeLogScrollView(for: normalLogView)

        failuresTabItem.label = "Failures (0)"
        failuresTabItem.view = makeLogScrollView(for: failuresLogView)

        logTabs.addTabViewItem(runningTabItem)
        logTabs.addTabViewItem(normalTabItem)
        logTabs.addTabViewItem(failuresTabItem)
        logTabs.selectTabViewItem(runningTabItem)

        // Main vertical stack
        let stack = NSStackView(views: [mediaRow, optionsRow, videoOptionsBox, inputRow, outputRow, actionRow, statusRow, logTabs])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 10
        stack.translatesAutoresizingMaskIntoConstraints = false
        root.addSubview(stack)

        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: root.topAnchor, constant: 14),
            stack.leadingAnchor.constraint(equalTo: root.leadingAnchor, constant: 14),
            stack.trailingAnchor.constraint(equalTo: root.trailingAnchor, constant: -14),
            stack.bottomAnchor.constraint(equalTo: root.bottomAnchor, constant: -14),

            mediaRow.widthAnchor.constraint(equalTo: stack.widthAnchor),
            optionsRow.widthAnchor.constraint(equalTo: stack.widthAnchor),
            videoOptionsBox.widthAnchor.constraint(equalTo: stack.widthAnchor),
            inputRow.widthAnchor.constraint(equalTo: stack.widthAnchor),
            outputRow.widthAnchor.constraint(equalTo: stack.widthAnchor),
            actionRow.widthAnchor.constraint(equalTo: stack.widthAnchor),
            statusRow.widthAnchor.constraint(equalTo: stack.widthAnchor),
            logTabs.widthAnchor.constraint(equalTo: stack.widthAnchor),
            logTabs.heightAnchor.constraint(greaterThanOrEqualToConstant: 180),
        ])
    }

    private func makeVideoLabel(_ text: String) -> NSTextField {
        let label = NSTextField(labelWithString: text)
        label.alignment = .right
        label.font = NSFont.systemFont(ofSize: 11, weight: .medium)
        label.translatesAutoresizingMaskIntoConstraints = false
        label.widthAnchor.constraint(equalToConstant: 96).isActive = true
        return label
    }

    private func makeVideoRow(leftLabel: String, leftControl: NSView, rightLabel: String, rightControl: NSView) -> NSStackView {
        leftControl.setContentHuggingPriority(.defaultLow, for: .horizontal)
        rightControl.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let leftPair = NSStackView(views: [makeVideoLabel(leftLabel), leftControl])
        leftPair.orientation = .horizontal
        leftPair.alignment = .centerY
        leftPair.spacing = 6

        let rightPair = NSStackView(views: [makeVideoLabel(rightLabel), rightControl])
        rightPair.orientation = .horizontal
        rightPair.alignment = .centerY
        rightPair.spacing = 6

        let row = NSStackView(views: [leftPair, rightPair])
        row.orientation = .horizontal
        row.distribution = .fillEqually
        row.alignment = .centerY
        row.spacing = 10
        return row
    }

    private func buildVideoOptionsBox() {
        videoOptionsBox.title = "Video Options (PSP / MP4)"
        videoOptionsBox.titleFont = NSFont.systemFont(ofSize: 11, weight: .semibold)
        videoOptionsBox.contentViewMargins = NSSize(width: 8, height: 6)
        videoOptionsBox.translatesAutoresizingMaskIntoConstraints = false
        videoOptionsBox.isHidden = true

        for base in VideoBaseResolution.allCases {
            videoResBasePopup.addItem(withTitle: base.title)
        }
        videoResBasePopup.target = self
        videoResBasePopup.action = #selector(videoBaseResolutionChanged)
        videoAspectPopup.target = self
        videoAspectPopup.action = #selector(videoAspectChanged)

        for p in Self.videoPresets { videoPresetPopup.addItem(withTitle: p) }
        videoPresetPopup.selectItem(withTitle: "slow")

        for c in Self.videoCrfValues { videoCrfPopup.addItem(withTitle: "\(c)") }
        videoCrfPopup.selectItem(withTitle: "24")

        for cpu in Self.videoCpuValues { videoCpusPopup.addItem(withTitle: "\(cpu)") }
        videoCpusPopup.selectItem(withTitle: "\(VideoOptions.defaultCPUs())")
        videoCpusPopup.target = self
        videoCpusPopup.action = #selector(videoCpusChanged)

        syncVideoWorkerOptions(preferredWorkers: min(2, VideoOptions.defaultCPUs()))

        for ab in Self.videoAudioBitrates { videoAudioBitratePopup.addItem(withTitle: ab) }
        videoAudioBitratePopup.selectItem(withTitle: "128k")

        for m in Self.videoSplitMinutes {
            videoAutoSplitPopup.addItem(withTitle: m == 0 ? "0 (Off)" : "\(m) min")
        }
        videoAutoSplitPopup.selectItem(withTitle: "120 min")

        for sm in Self.videoScaleModes { videoScaleModePopup.addItem(withTitle: sm) }
        videoScaleModePopup.selectItem(withTitle: "pad")

        for pr in Self.videoProfiles { videoProfilePopup.addItem(withTitle: pr) }
        videoProfilePopup.selectItem(withTitle: "auto")

        for popup in [
            videoResBasePopup, videoAspectPopup, videoPresetPopup, videoCrfPopup,
            videoCpusPopup, videoWorkersPopup, videoAudioBitratePopup, videoAutoSplitPopup,
            videoScaleModePopup, videoProfilePopup,
        ] {
            popup.controlSize = .small
            popup.font = NSFont.systemFont(ofSize: 11)
        }

        videoFinalResLabel.font = NSFont.systemFont(ofSize: 11, weight: .semibold)
        videoFinalResLabel.textColor = .secondaryLabelColor

        videoBurnSubsCheckbox.state = .on
        videoBurnSubsCheckbox.controlSize = .small
        videoBurnSubsCheckbox.font = NSFont.systemFont(ofSize: 11)
        videoBurnSubsCheckbox.toolTip = "Auto-burn external .ass/.srt or embedded English subtitles (libass)"

        videoRecursiveCheckbox.state = .on
        videoRecursiveCheckbox.controlSize = .small
        videoRecursiveCheckbox.font = NSFont.systemFont(ofSize: 11)
        videoRecursiveCheckbox.toolTip = "Include subfolders when converting a video folder"

        videoOverwriteCheckbox.state = .off
        videoOverwriteCheckbox.controlSize = .small
        videoOverwriteCheckbox.font = NSFont.systemFont(ofSize: 11)
        videoOverwriteCheckbox.toolTip = "Overwrite existing output files (--overwrite)"

        let row1 = makeVideoRow(leftLabel: "Speed Preset:", leftControl: videoPresetPopup, rightLabel: "Quality (CRF):", rightControl: videoCrfPopup)
        let row2 = makeVideoRow(leftLabel: "CPUs (1/2/4/8):", leftControl: videoCpusPopup, rightLabel: "Parallel Videos:", rightControl: videoWorkersPopup)
        let row3 = makeVideoRow(leftLabel: "Audio Bitrate:", leftControl: videoAudioBitratePopup, rightLabel: "Auto-Split:", rightControl: videoAutoSplitPopup)
        let row4 = makeVideoRow(leftLabel: "Scale Mode:", leftControl: videoScaleModePopup, rightLabel: "H.264 Profile:", rightControl: videoProfilePopup)
        let row5 = makeVideoRow(leftLabel: "Resolution:", leftControl: videoResBasePopup, rightLabel: "Aspect Ratio:", rightControl: videoAspectPopup)

        let finalRow = NSStackView(views: [makeVideoLabel("Output:"), videoFinalResLabel])
        finalRow.orientation = .horizontal
        finalRow.alignment = .centerY
        finalRow.spacing = 6

        let checkSpacer = NSView()
        checkSpacer.setContentHuggingPriority(.defaultLow, for: .horizontal)
        let checkRow = NSStackView(views: [videoBurnSubsCheckbox, videoRecursiveCheckbox, videoOverwriteCheckbox, checkSpacer])
        checkRow.orientation = .horizontal
        checkRow.alignment = .centerY
        checkRow.spacing = 12

        let inner = NSStackView(views: [row1, row2, row3, row4, row5, finalRow, checkRow])
        inner.orientation = .vertical
        inner.alignment = .leading
        inner.spacing = 6
        inner.translatesAutoresizingMaskIntoConstraints = false
        videoOptionsBox.contentView?.addSubview(inner)
        if let content = videoOptionsBox.contentView {
            NSLayoutConstraint.activate([
                inner.topAnchor.constraint(equalTo: content.topAnchor, constant: 4),
                inner.leadingAnchor.constraint(equalTo: content.leadingAnchor, constant: 4),
                inner.trailingAnchor.constraint(equalTo: content.trailingAnchor, constant: -4),
                inner.bottomAnchor.constraint(equalTo: content.bottomAnchor, constant: -4),
                row1.widthAnchor.constraint(equalTo: inner.widthAnchor),
                row2.widthAnchor.constraint(equalTo: inner.widthAnchor),
                row3.widthAnchor.constraint(equalTo: inner.widthAnchor),
                row4.widthAnchor.constraint(equalTo: inner.widthAnchor),
                row5.widthAnchor.constraint(equalTo: inner.widthAnchor),
                finalRow.widthAnchor.constraint(equalTo: inner.widthAnchor),
                checkRow.widthAnchor.constraint(equalTo: inner.widthAnchor),
            ])
        }

        syncVideoAspectOptions(preferredKey: "psp")
    }

    private func syncVideoAspectOptions(preferredKey: String? = nil) {
        let base = VideoBaseResolution(rawValue: videoResBasePopup.indexOfSelectedItem) ?? .psp
        let opts = base.aspectOptions
        videoAspectPopup.removeAllItems()
        for opt in opts {
            videoAspectPopup.addItem(withTitle: opt.title)
        }
        if let key = preferredKey, let idx = opts.firstIndex(where: { $0.cliKey == key }) {
            videoAspectPopup.selectItem(at: idx)
        } else {
            videoAspectPopup.selectItem(at: 0)
        }
        videoAspectPopup.isEnabled = !isRunning && base != .psp
        updateVideoFinalResolutionLabel()
    }

    private func updateVideoFinalResolutionLabel() {
        let base = VideoBaseResolution(rawValue: videoResBasePopup.indexOfSelectedItem) ?? .psp
        let opts = base.aspectOptions
        let idx = max(0, min(videoAspectPopup.indexOfSelectedItem, opts.count - 1))
        let chosen = opts[idx]
        videoFinalResLabel.stringValue = "\(chosen.dims)  (suffix: _\(chosen.cliKey).mp4  ·  H.264/AAC)"
    }

    private func selectedVideoCPUs() -> Int {
        Self.videoCpuValues[max(0, min(videoCpusPopup.indexOfSelectedItem, Self.videoCpuValues.count - 1))]
    }

    private func syncVideoWorkerOptions(preferredWorkers: Int? = nil) {
        let cpus = selectedVideoCPUs()
        let allowed = Self.videoWorkerValues.filter { $0 <= cpus }
        let current = preferredWorkers ?? Int(videoWorkersPopup.titleOfSelectedItem ?? "") ?? 2
        let target = min(max(1, current), cpus)
        videoWorkersPopup.removeAllItems()
        for w in allowed {
            videoWorkersPopup.addItem(withTitle: "\(w)")
        }
        let best = allowed.last(where: { $0 <= target }) ?? allowed[0]
        videoWorkersPopup.selectItem(withTitle: "\(best)")
    }

    private func applyVideoOptions(_ opts: VideoOptions) {
        let base: VideoBaseResolution
        switch opts.resolutionKey {
        case "480pw", "480p", "480pd": base = .p480
        case "720pw", "720p": base = .p720
        default: base = .psp
        }
        videoResBasePopup.selectItem(at: base.rawValue)
        syncVideoAspectOptions(preferredKey: opts.resolutionKey)
        videoPresetPopup.selectItem(withTitle: opts.preset)
        videoCrfPopup.selectItem(withTitle: "\(opts.crf)")
        videoCpusPopup.selectItem(withTitle: "\(opts.cpus)")
        syncVideoWorkerOptions(preferredWorkers: opts.workers)
        videoAudioBitratePopup.selectItem(withTitle: opts.audioBitrate)
        let splitTitle = opts.maxPartMinutes == 0 ? "0 (Off)" : "\(opts.maxPartMinutes) min"
        videoAutoSplitPopup.selectItem(withTitle: splitTitle)
        videoScaleModePopup.selectItem(withTitle: opts.scaleMode)
        videoProfilePopup.selectItem(withTitle: Self.videoProfiles.contains(opts.profile) ? opts.profile : "auto")
        videoBurnSubsCheckbox.state = opts.burnSubtitles ? .on : .off
        videoRecursiveCheckbox.state = opts.recursive ? .on : .off
        videoOverwriteCheckbox.state = opts.overwrite ? .on : .off
    }

    private func currentVideoOptions() -> VideoOptions {
        let base = VideoBaseResolution(rawValue: videoResBasePopup.indexOfSelectedItem) ?? .psp
        let aspectOpts = base.aspectOptions
        let aspectIdx = max(0, min(videoAspectPopup.indexOfSelectedItem, aspectOpts.count - 1))
        let resKey = aspectOpts[aspectIdx].cliKey
        let preset = Self.videoPresets[max(0, min(videoPresetPopup.indexOfSelectedItem, Self.videoPresets.count - 1))]
        let crf = Self.videoCrfValues[max(0, min(videoCrfPopup.indexOfSelectedItem, Self.videoCrfValues.count - 1))]
        let cpus = selectedVideoCPUs()
        let rawWorkers = Int(videoWorkersPopup.titleOfSelectedItem ?? "") ?? 1
        let workers = max(1, min(rawWorkers, cpus))
        let audioBitrate = Self.videoAudioBitrates[max(0, min(videoAudioBitratePopup.indexOfSelectedItem, Self.videoAudioBitrates.count - 1))]
        let splitMin = Self.videoSplitMinutes[max(0, min(videoAutoSplitPopup.indexOfSelectedItem, Self.videoSplitMinutes.count - 1))]
        let scaleMode = Self.videoScaleModes[max(0, min(videoScaleModePopup.indexOfSelectedItem, Self.videoScaleModes.count - 1))]
        let profile = Self.videoProfiles[max(0, min(videoProfilePopup.indexOfSelectedItem, Self.videoProfiles.count - 1))]
        return VideoOptions(
            resolutionKey: resKey,
            preset: preset,
            crf: crf,
            cpus: cpus,
            workers: workers,
            audioBitrate: audioBitrate,
            maxPartMinutes: splitMin,
            scaleMode: scaleMode,
            profile: profile,
            burnSubtitles: videoBurnSubsCheckbox.state == .on,
            recursive: videoRecursiveCheckbox.state == .on,
            overwrite: videoOverwriteCheckbox.state == .on
        )
    }

    private func updateVideoPanelVisibility(animated: Bool) {
        let shouldShow = selectedMedia.hasVideo
        guard shouldShow != videoPanelExpanded || videoOptionsBox.isHidden == shouldShow else { return }
        videoPanelExpanded = shouldShow
        videoOptionsBox.isHidden = !shouldShow
        guard let win = window else { return }
        let delta: CGFloat = shouldShow ? 215 : -215
        var frame = win.frame
        let minH: CGFloat = shouldShow ? 645 : 430
        win.minSize = NSSize(width: 560, height: minH)
        let newHeight = max(minH, frame.size.height + delta)
        let actualDelta = newHeight - frame.size.height
        frame.origin.y -= actualDelta
        frame.size.height = newHeight
        win.setFrame(frame, display: true, animate: animated)
    }

    private func makeFieldLabel(_ text: String) -> NSTextField {
        let label = NSTextField(labelWithString: text)
        label.alignment = .right
        label.font = NSFont.systemFont(ofSize: 12, weight: .medium)
        label.translatesAutoresizingMaskIntoConstraints = false
        label.widthAnchor.constraint(equalToConstant: 54).isActive = true
        return label
    }

    private var selectedMedia: MediaChoice {
        MediaChoice(rawValue: mediaPopup.indexOfSelectedItem) ?? .pictures
    }

    private var selectedEffort: EffortChoice {
        EffortChoice(rawValue: effortPopup.indexOfSelectedItem) ?? .normal
    }

    private var useHeuristicClassifier: Bool {
        heuristicCheckbox.state == .on
    }

    private var useForceMusic: Bool {
        forceMusicCheckbox.state == .on
    }

    private func isDirectory(_ url: URL) -> Bool {
        var isDir: ObjCBool = false
        return FileManager.default.fileExists(atPath: url.path, isDirectory: &isDir) && isDir.boolValue
    }

    private func defaultOutputURL() -> URL? {
        guard let first = inputURLs.first else { return nil }
        if inputURLs.count == 1 && isDirectory(first) {
            let suffix = (selectedMedia == .audio) ? "_mp3" : "_compressed"
            return first.deletingLastPathComponent().appendingPathComponent(first.lastPathComponent + suffix)
        }
        return first.deletingLastPathComponent().appendingPathComponent("compresi_out")
    }

    private func effectiveOutputURL() -> URL? {
        outputURL ?? defaultOutputURL()
    }

    private func setInputs(_ urls: [URL]) {
        guard !isRunning else { return }
        inputURLs = urls
        updateUIState()
    }

    // MARK: - Pause / Resume Persistence

    private func restorePausedTaskIfPresent() {
        guard let paused = PausedTaskStore.load(), !paused.inputPaths.isEmpty else { return }
        savedPausedTask = paused
        inputURLs = paused.inputPaths.map { URL(fileURLWithPath: $0) }
        outputURL = paused.customOutputPath.map { URL(fileURLWithPath: $0) }
        lastRunOutputURL = URL(fileURLWithPath: paused.effectiveOutputPath)
        if let media = MediaChoice(rawValue: paused.mediaRaw) {
            mediaPopup.selectItem(at: media.rawValue)
        }
        if let effort = EffortChoice(rawValue: paused.effortRaw) {
            effortPopup.selectItem(at: effort.rawValue)
        }
        if let vopts = paused.videoOptions {
            applyVideoOptions(vopts)
        }
        heuristicCheckbox.state = paused.useHeuristic ? .on : .off
        forceMusicCheckbox.state = (paused.forceMusic ?? false) ? .on : .off
        completedCount = paused.completedCount
        failureCount = paused.failureCount
        updateVideoPanelVisibility(animated: false)

        let when = Self.pausedDateFormatter.string(from: paused.pausedAt)
        setStatus("Paused task saved (\(when)) — click Resume to continue")
    }

    private func saveCurrentTaskAsPaused() {
        guard isCompressionTask, !activeQueueInputs.isEmpty, let baseOut = activeQueueBaseOut else {
            return
        }
        let task = PausedTask(
            inputPaths: activeQueueInputs.map(\.path),
            nextIndex: min(activeQueueIndex, activeQueueInputs.count - 1),
            customOutputPath: outputURL?.path,
            effectiveOutputPath: baseOut.path,
            mediaRaw: activeQueueMedia.rawValue,
            effortRaw: activeQueueEffort.rawValue,
            videoOptions: activeQueueVideoOpts,
            useHeuristic: activeQueueUseHeuristic,
            forceMusic: activeQueueForceMusic,
            pausedAt: Date(),
            completedCount: completedCount,
            failureCount: failureCount
        )
        savedPausedTask = task
        PausedTaskStore.save(task)
    }

    private func clearPausedTask() {
        savedPausedTask = nil
        PausedTaskStore.clear()
    }

    private func updateUIState() {
        // Input display
        if inputURLs.isEmpty {
            inputSummaryView.string = "Drop files or a folder here, or click Select…"
            inputSummaryView.textColor = .placeholderTextColor
        } else {
            let lines = inputURLs.map { url -> String in
                if isDirectory(url) {
                    let count = countVisibleFiles(in: url)
                    return "[Folder] \(url.path) (\(count) file\(count == 1 ? "" : "s"))"
                }
                return "[File] \(url.path)"
            }
            inputSummaryView.string = lines.joined(separator: "\n")
            inputSummaryView.textColor = .textColor
        }

        // Output display
        if let custom = outputURL {
            outputField.stringValue = custom.path
            outputField.placeholderString = ""
        } else {
            outputField.stringValue = ""
            if let def = defaultOutputURL() {
                outputField.placeholderString = "Optional (default: \(def.path))"
            } else {
                outputField.placeholderString = "Optional (defaults to sibling output folder)"
            }
        }

        // Controls enabled state
        mediaPopup.isEnabled = !isRunning
        effortPopup.isEnabled = !isRunning
        let baseRes = VideoBaseResolution(rawValue: videoResBasePopup.indexOfSelectedItem) ?? .psp
        videoResBasePopup.isEnabled = !isRunning
        videoAspectPopup.isEnabled = !isRunning && baseRes != .psp
        videoPresetPopup.isEnabled = !isRunning
        videoCrfPopup.isEnabled = !isRunning
        videoCpusPopup.isEnabled = !isRunning
        videoWorkersPopup.isEnabled = !isRunning && selectedVideoCPUs() > 1
        videoAudioBitratePopup.isEnabled = !isRunning
        videoAutoSplitPopup.isEnabled = !isRunning
        videoScaleModePopup.isEnabled = !isRunning
        videoProfilePopup.isEnabled = !isRunning
        videoBurnSubsCheckbox.isEnabled = !isRunning
        videoRecursiveCheckbox.isEnabled = !isRunning
        videoOverwriteCheckbox.isEnabled = !isRunning
        heuristicCheckbox.isEnabled = !isRunning && selectedMedia.hasAudio
        forceMusicCheckbox.isEnabled = !isRunning && selectedMedia.hasAudio
        selectInputButton.isEnabled = !isRunning
        clearInputButton.isEnabled = !isRunning && !inputURLs.isEmpty
        chooseOutputButton.isEnabled = !isRunning
        clearOutputButton.isEnabled = !isRunning && outputURL != nil
        debugButton.isEnabled = !isRunning
        runButton.isEnabled = !isRunning && !inputURLs.isEmpty
        stopButton.isEnabled = isRunning || savedPausedTask != nil
        openOutputButton.isEnabled = !isRunning && (lastRunOutputURL != nil || outputURL != nil)

        if isRunning {
            pauseResumeButton.title = "Pause"
            pauseResumeButton.isEnabled = isCompressionTask && !isPausing
            spinner.startAnimation(nil)
        } else if savedPausedTask != nil {
            pauseResumeButton.title = "Resume"
            pauseResumeButton.isEnabled = true
            spinner.stopAnimation(nil)
        } else {
            pauseResumeButton.title = "Pause"
            pauseResumeButton.isEnabled = false
            spinner.stopAnimation(nil)
        }
    }

    // MARK: - Tabbed Logging & Process Tracking

    private func timestampPrefix() -> String {
        "[\(Self.timeFormatter.string(from: Date()))] "
    }

    private func formatElapsed(_ seconds: TimeInterval) -> String {
        let total = max(0, Int(seconds))
        let mins = total / 60
        let secs = total % 60
        return String(format: "%02d:%02d", mins, secs)
    }

    private func appendStyled(_ text: String, to view: NSTextView, color: NSColor = .textColor) {
        let attrs: [NSAttributedString.Key: Any] = [
            .font: NSFont.monospacedSystemFont(ofSize: 11, weight: .regular),
            .foregroundColor: color,
        ]
        view.textStorage?.append(NSAttributedString(string: text, attributes: attrs))
        view.scrollToEndOfDocument(nil)
    }

    private func appendNormal(_ text: String, color: NSColor = .textColor) {
        appendStyled(text, to: normalLogView, color: color)
    }

    private func appendFailure(_ text: String, countFailure: Bool = true) {
        if countFailure {
            failureCount += 1
        }
        appendStyled(timestampPrefix() + text, to: failuresLogView, color: .systemRed)
        failuresLogView.needsDisplay = true
        updateTabTitles()
    }

    private func appendFailureDetail(_ text: String) {
        appendStyled(text, to: failuresLogView, color: .systemRed)
        failuresLogView.needsDisplay = true
    }

    private func countVisibleFiles(in folder: URL) -> Int {
        guard let enumerator = FileManager.default.enumerator(
            at: folder,
            includingPropertiesForKeys: [.isRegularFileKey, .isHiddenKey],
            options: [.skipsHiddenFiles, .skipsPackageDescendants]
        ) else {
            return 0
        }
        var count = 0
        for case let fileURL as URL in enumerator {
            if (try? fileURL.resourceValues(forKeys: [.isRegularFileKey]).isRegularFile) == true {
                count += 1
            }
        }
        return count
    }

    private func initRunLogFile(repo: URL, preserve: Bool) {
        let dir = repo.appendingPathComponent(".audioconvert", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let url = dir.appendingPathComponent("gui_last_run.log")
        runLogFileURL = url
        if !preserve {
            try? "=== Compresi GUI Log (\(Date())) ===\n".write(to: url, atomically: true, encoding: .utf8)
        }
    }

    private func writeToRunLogFile(_ text: String) {
        guard let url = runLogFileURL, let data = text.data(using: .utf8) else { return }
        if let handle = try? FileHandle(forWritingTo: url) {
            handle.seekToEndOfFile()
            handle.write(data)
            try? handle.close()
        } else {
            try? data.write(to: url, options: .atomic)
        }
    }

    private func resetLogsForNewRun(taskTitle: String, preserveLogs: Bool = false) {
        lineBuffer = ""
        capturingFailureBlock = false
        activeTaskTitle = taskTitle
        activeCommandSummary = ""
        activeStage = preserveLogs ? "Resuming…" : "Starting…"
        activeItems = []
        activeItemIsPlaceholder = false
        if !preserveLogs {
            processedSubfiles = []
            completedCount = 0
            failureCount = 0
            normalLogView.string = ""
            failuresLogView.string = ""
        }
        lastRunSummaryLine = ""
        runStartDate = Date()

        startElapsedTimer()
        refreshRunningView()
        updateTabTitles()
        logTabs.selectTabViewItem(runningTabItem)
    }

    private func startElapsedTimer() {
        elapsedTimer?.invalidate()
        elapsedTimer = Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true) { [weak self] _ in
            self?.refreshRunningView()
        }
    }

    private func stopElapsedTimer() {
        elapsedTimer?.invalidate()
        elapsedTimer = nil
    }

    private func updateTabTitles() {
        let activeCount = isRunning ? max(1, activeItems.count) : 0
        runningTabItem.label = "Running (\(activeCount))"
        normalTabItem.label = "Normal (\(completedCount))"
        failuresTabItem.label = "Failures (\(failureCount))"
    }

    private func refreshRunningView() {
        if !isRunning {
            var lines: [String] = []
            if let paused = savedPausedTask {
                let when = Self.pausedDateFormatter.string(from: paused.pausedAt)
                let mediaTitle = MediaChoice(rawValue: paused.mediaRaw)?.title ?? "Pictures"
                lines.append("Paused task saved on \(when)")
                lines.append("Media:     \(mediaTitle) · Item \(paused.nextIndex + 1)/\(paused.inputPaths.count)")
                lines.append("Output:    \(paused.effectiveOutputPath)")
                lines.append("Progress:  \(paused.completedCount) completed · \(paused.failureCount) failed")
                lines.append("")
                lines.append("Click Resume to continue (already-finished sub-files will be skipped automatically).")
                lines.append("You can safely close Compresi and resume later.")
            } else {
                lines.append("No active processes.")
                if !lastRunSummaryLine.isEmpty {
                    lines.append("")
                    lines.append("Last run: \(lastRunSummaryLine)")
                    lines.append("Completed: \(completedCount) · Failures: \(failureCount)")
                }
            }
            if !processedSubfiles.isEmpty {
                lines.append("")
                lines.append("Processed sub-files (\(processedSubfiles.count)):")
                for entry in processedSubfiles {
                    lines.append("  \(entry)")
                }
            }
            runningLogView.string = lines.joined(separator: "\n")
            runningLogView.textColor = savedPausedTask != nil ? .textColor : .secondaryLabelColor
            return
        }

        let elapsed = runStartDate.map { formatElapsed(Date().timeIntervalSince($0)) } ?? "00:00"
        var lines: [String] = [
            "Task:      \(activeTaskTitle)",
            "Elapsed:   \(elapsed)",
            "Progress:  \(completedCount) completed · \(failureCount) failed",
        ]
        if !activeCommandSummary.isEmpty {
            lines.append("Current:   \(activeCommandSummary)")
        }
        if !activeStage.isEmpty {
            lines.append("Stage:     \(activeStage)")
        }
        lines.append("")
        if activeItems.isEmpty {
            lines.append("Currently running: waiting for next sub-file…")
        } else {
            lines.append("Currently running (\(activeItems.count)):")
            for item in activeItems {
                lines.append("  ▸ \(item)")
            }
        }
        if !processedSubfiles.isEmpty {
            lines.append("")
            lines.append("Processed sub-files (\(processedSubfiles.count)):")
            for entry in processedSubfiles.reversed() {
                lines.append("  \(entry)")
            }
        }
        runningLogView.string = lines.joined(separator: "\n")
        runningLogView.textColor = .textColor
    }

    private func extractFileName(fromTaggedLine line: String) -> String? {
        guard let closeBracket = line.range(of: "] ", options: [], range: line.index(line.startIndex, offsetBy: min(10, line.count))..<line.endIndex) else {
            return nil
        }
        let rest = String(line[closeBracket.upperBound...])
        if let dash = rest.range(of: " — ") {
            return String(rest[..<dash.lowerBound])
        }
        if let paren = rest.range(of: " (") {
            return String(rest[..<paren.lowerBound])
        }
        return rest.trimmingCharacters(in: .whitespaces)
    }

    private func removeActiveItem(matchingLine line: String) {
        if let name = extractFileName(fromTaggedLine: line),
           let idx = activeItems.firstIndex(where: { $0.contains(name) }) {
            activeItems.remove(at: idx)
        } else if !activeItems.isEmpty {
            activeItems.removeFirst()
        }
    }

    private func isFailureLine(_ trimmed: String) -> Bool {
        if trimmed.hasPrefix("[fail]") { return true }
        // Never treat Rich summary table rows or non-error skip/passthrough lines as failures.
        if let first = trimmed.first, "│┃┌├└┏┡┗─━".contains(first) {
            return false
        }
        let lower = trimmed.lowercased()
        if lower.contains("skipped_") || lower.contains("passthrough") || lower.contains("reference_min_v_failed") {
            return false
        }
        let markers = [
            "error:",
            "traceback (most recent call last)",
            "missingtoolerror",
            "assertionerror",
            "validation failed",
            "problem(s) found",
            "audioconvert convert:",
            "audioconvert doctor:",
            "required dependencies missing",
            "command not found",
            "failed (exit ",
            "would reformat ",
        ]
        if trimmed.hasPrefix("FAILED ") || trimmed.hasPrefix("ERROR ") || markers.contains(where: { lower.contains($0) }) {
            if lower.contains("0 failed") || lower.contains("0 error") {
                return false
            }
            return true
        }
        return false
    }

    private func ingestProcessOutput(_ chunk: String) {
        writeToRunLogFile(chunk)
        lineBuffer += chunk.replacingOccurrences(of: "\r\n", with: "\n").replacingOccurrences(of: "\r", with: "\n")
        while let newlineIdx = lineBuffer.firstIndex(of: "\n") {
            let line = String(lineBuffer[..<newlineIdx])
            lineBuffer.removeSubrange(...newlineIdx)
            handleProcessLine(line)
        }
    }

    private func flushLineBuffer() {
        guard !lineBuffer.isEmpty else { return }
        let rem = lineBuffer
        lineBuffer = ""
        handleProcessLine(rem)
    }

    private func handleProcessLine(_ rawLine: String) {
        let trimmed = rawLine.trimmingCharacters(in: .whitespaces)
        if trimmed.isEmpty {
            appendNormal("\n")
            return
        }

        if trimmed.hasPrefix("[progress] ") {
            let detail = String(trimmed.dropFirst("[progress] ".count))
            activeStage = detail
            setStatus(detail)
            if let dash = detail.range(of: " — ") {
                let rawLabel = String(detail[..<dash.lowerBound])
                let progressSuffix = String(detail[dash.lowerBound...])
                let matchKey: String
                if let partRange = rawLabel.range(of: " (part ") {
                    matchKey = String(rawLabel[..<partRange.lowerBound])
                } else {
                    matchKey = rawLabel
                }
                if let idx = activeItems.firstIndex(where: { $0.contains(matchKey) }) {
                    let existing = activeItems[idx]
                    let baseItem: String
                    if let existingDash = existing.range(of: " — ") {
                        baseItem = String(existing[..<existingDash.lowerBound])
                    } else {
                        baseItem = existing
                    }
                    activeItems[idx] = baseItem + progressSuffix
                }
            }
            refreshRunningView()
            return
        }

        if trimmed.hasPrefix("[stage] ") {
            let detail = String(trimmed.dropFirst("[stage] ".count))
            activeStage = detail
            setStatus(detail)
            appendNormal(timestampPrefix() + "▸ " + detail + "\n", color: .labelColor)
            refreshRunningView()
            return
        }

        if trimmed.hasPrefix("[running] ") {
            let detail = String(trimmed.dropFirst("[running] ".count))
            if activeItemIsPlaceholder {
                activeItems.removeAll()
                activeItemIsPlaceholder = false
            }
            activeItems.append(detail)
            setStatus("Running: \(detail)")
            appendNormal(timestampPrefix() + "… " + detail + "\n", color: .secondaryLabelColor)
            refreshRunningView()
            updateTabTitles()
            return
        }

        if trimmed.hasPrefix("[ok] ") {
            let detail = String(trimmed.dropFirst("[ok] ".count))
            if activeItemIsPlaceholder {
                activeItems.removeAll()
                activeItemIsPlaceholder = false
            } else {
                removeActiveItem(matchingLine: trimmed)
            }
            completedCount += 1
            processedSubfiles.append("✓ " + detail)
            appendNormal(timestampPrefix() + "✓ " + detail + "\n", color: .systemGreen)
            refreshRunningView()
            updateTabTitles()
            return
        }

        if trimmed.hasPrefix("[fail] ") {
            let detail = String(trimmed.dropFirst("[fail] ".count))
            if activeItemIsPlaceholder {
                activeItems.removeAll()
                activeItemIsPlaceholder = false
            } else {
                removeActiveItem(matchingLine: trimmed)
            }
            processedSubfiles.append("✗ " + detail)
            appendNormal(timestampPrefix() + "✗ " + detail + "\n", color: .systemRed)
            appendFailure("✗ " + detail + "\n")
            refreshRunningView()
            return
        }

        // build.sh / test.sh step lines ("==> ...") and "PASS ..."
        if trimmed.hasPrefix("==> ") {
            capturingFailureBlock = false
            let step = String(trimmed.dropFirst("==> ".count))
            activeStage = step
            activeItems = [step]
            activeItemIsPlaceholder = false
            setStatus(step)
            appendNormal(timestampPrefix() + rawLine + "\n", color: .labelColor)
            refreshRunningView()
            updateTabTitles()
            return
        }

        if trimmed.hasPrefix("PASS ") {
            capturingFailureBlock = false
            completedCount += 1
            appendNormal(timestampPrefix() + rawLine + "\n", color: .systemGreen)
            refreshRunningView()
            updateTabTitles()
            return
        }

        // Capture pytest failure/error sections and Python tracebacks in full in the Failures tab.
        if trimmed.contains("=== FAILURES ===") || trimmed.contains("=== ERRORS ===") {
            capturingFailureBlock = true
            appendNormal(rawLine + "\n", color: .systemRed)
            appendFailureDetail(rawLine + "\n")
            return
        }
        if trimmed.contains("=== short test summary info ===") {
            capturingFailureBlock = false
            appendNormal(rawLine + "\n", color: .systemRed)
            appendFailureDetail("\n" + rawLine + "\n")
            return
        }

        if isFailureLine(trimmed) {
            if trimmed.lowercased().contains("traceback (most recent call last)") {
                capturingFailureBlock = true
            }
            appendNormal(rawLine + "\n", color: .systemRed)
            appendFailure(rawLine + "\n")
            refreshRunningView()
            return
        }

        if capturingFailureBlock {
            appendNormal(rawLine + "\n", color: .systemRed)
            appendFailureDetail(rawLine + "\n")
            return
        }

        appendNormal(rawLine + "\n")
    }

    private func setStatus(_ text: String, isError: Bool = false) {
        statusLabel.stringValue = text
        statusLabel.textColor = isError ? .systemRed : .secondaryLabelColor
    }

    // MARK: - Repo Resolution

    private func isValidRepo(_ url: URL) -> Bool {
        let fm = FileManager.default
        return fm.fileExists(atPath: url.appendingPathComponent("build.sh").path)
            && fm.fileExists(atPath: url.appendingPathComponent("pyproject.toml").path)
    }

    private func resolveRepoRoot() -> URL? {
        if let plistPath = Bundle.main.object(forInfoDictionaryKey: "CompresiRepoPath") as? String {
            let url = URL(fileURLWithPath: plistPath)
            if isValidRepo(url) { return url }
        }
        var probe = Bundle.main.bundleURL.deletingLastPathComponent()
        for _ in 0..<4 {
            if isValidRepo(probe) { return probe }
            probe = probe.deletingLastPathComponent()
        }
        if let saved = UserDefaults.standard.string(forKey: "CompresiRepoPath") {
            let url = URL(fileURLWithPath: saved)
            if isValidRepo(url) { return url }
        }

        let panel = NSOpenPanel()
        panel.title = "Locate Compresi Repository"
        panel.message = "Select the compresi folder containing build.sh and test.sh"
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = false
        if panel.runModal() == .OK, let chosen = panel.url, isValidRepo(chosen) {
            UserDefaults.standard.set(chosen.path, forKey: "CompresiRepoPath")
            return chosen
        }
        return nil
    }

    // MARK: - Actions

    @objc private func mediaChanged() {
        updateVideoPanelVisibility(animated: true)
        updateUIState()
    }

    @objc private func videoBaseResolutionChanged() {
        syncVideoAspectOptions()
        let base = VideoBaseResolution(rawValue: videoResBasePopup.indexOfSelectedItem) ?? .psp
        videoAutoSplitPopup.selectItem(withTitle: base == .psp ? "120 min" : "0 (Off)")
    }

    @objc private func videoCpusChanged() {
        syncVideoWorkerOptions()
        updateUIState()
    }

    @objc private func videoAspectChanged() {
        updateVideoFinalResolutionLabel()
    }

    @objc private func selectInputs() {
        let panel = NSOpenPanel()
        panel.title = "Select Input"
        panel.message = "Select 1 file, multiple files, or a folder"
        panel.prompt = "Select"
        panel.canChooseFiles = true
        panel.canChooseDirectories = true
        panel.allowsMultipleSelection = true
        if panel.runModal() == .OK, !panel.urls.isEmpty {
            setInputs(panel.urls)
        }
    }

    @objc private func clearInputs() {
        inputURLs = []
        updateUIState()
    }

    @objc private func chooseOutput() {
        let panel = NSOpenPanel()
        panel.title = "Select Output Folder"
        panel.prompt = "Choose"
        panel.canChooseFiles = false
        panel.canChooseDirectories = true
        panel.canCreateDirectories = true
        panel.allowsMultipleSelection = false
        if panel.runModal() == .OK, let url = panel.url {
            outputURL = url
            updateUIState()
        }
    }

    @objc private func clearOutput() {
        outputURL = nil
        updateUIState()
    }

    @objc private func clearLog() {
        normalLogView.string = ""
        failuresLogView.string = ""
        if !isRunning {
            processedSubfiles = []
            completedCount = 0
            failureCount = 0
            lastRunSummaryLine = ""
            refreshRunningView()
            updateTabTitles()
        }
    }

    @objc private func openOutputFolder() {
        guard let target = lastRunOutputURL ?? outputURL else { return }
        NSWorkspace.shared.open(target)
    }

    @objc private func togglePauseOrResume() {
        if isRunning {
            guard isCompressionTask, !isPausing else { return }
            isPausing = true
            saveCurrentTaskAsPaused()
            activeStage = "Pausing and saving checkpoint…"
            setStatus("Pausing…")
            appendNormal("\n" + timestampPrefix() + "[Pausing task — progress saved for Resume]\n", color: .systemOrange)
            refreshRunningView()
            updateUIState()
            runner.cancel()
        } else if let paused = savedPausedTask {
            resumePausedTask(paused)
        }
    }

    @objc private func stopCurrentTask() {
        if isRunning {
            isCancelled = true
            isPausing = false
            clearPausedTask()
            activeStage = "Stopping process…"
            setStatus("Stopping…")
            appendNormal("\n" + timestampPrefix() + "[Stopping process…]\n", color: .systemOrange)
            refreshRunningView()
            runner.cancel()
        } else if savedPausedTask != nil {
            clearPausedTask()
            setStatus("Cleared paused task")
            refreshRunningView()
            updateUIState()
        }
    }

    // MARK: - Run & Resume Compression

    @objc private func runCompression() {
        guard !isRunning, !inputURLs.isEmpty else { return }
        guard let baseOut = effectiveOutputURL() else { return }
        clearPausedTask()
        startCompression(
            inputs: inputURLs,
            startIndex: 0,
            baseOut: baseOut,
            media: selectedMedia,
            effort: selectedEffort,
            videoOpts: currentVideoOptions(),
            useHeuristic: useHeuristicClassifier && selectedMedia.hasAudio,
            forceMusic: useForceMusic && selectedMedia.hasAudio,
            isResuming: false
        )
    }

    private func resumePausedTask(_ paused: PausedTask) {
        let inputs = paused.inputPaths.map { URL(fileURLWithPath: $0) }
        guard !inputs.isEmpty else {
            clearPausedTask()
            updateUIState()
            return
        }
        let media = MediaChoice(rawValue: paused.mediaRaw) ?? .pictures
        let effort = EffortChoice(rawValue: paused.effortRaw) ?? .normal
        let videoOpts = paused.videoOptions ?? .defaults
        let baseOut = URL(fileURLWithPath: paused.effectiveOutputPath)
        inputURLs = inputs
        outputURL = paused.customOutputPath.map { URL(fileURLWithPath: $0) }
        mediaPopup.selectItem(at: media.rawValue)
        effortPopup.selectItem(at: effort.rawValue)
        applyVideoOptions(videoOpts)
        updateVideoPanelVisibility(animated: false)
        let forceMusic = paused.forceMusic ?? false
        heuristicCheckbox.state = paused.useHeuristic ? .on : .off
        forceMusicCheckbox.state = forceMusic ? .on : .off

        startCompression(
            inputs: inputs,
            startIndex: min(paused.nextIndex, inputs.count - 1),
            baseOut: baseOut,
            media: media,
            effort: effort,
            videoOpts: videoOpts,
            useHeuristic: paused.useHeuristic && media.hasAudio,
            forceMusic: forceMusic && media.hasAudio,
            isResuming: true
        )
    }

    private func startCompression(
        inputs: [URL],
        startIndex: Int,
        baseOut: URL,
        media: MediaChoice,
        effort: EffortChoice,
        videoOpts: VideoOptions,
        useHeuristic: Bool,
        forceMusic: Bool,
        isResuming: Bool
    ) {
        guard let repo = resolveRepoRoot() else {
            setStatus("Compresi repository not found", isError: true)
            return
        }

        let gateNote: String
        if !media.hasAudio {
            gateNote = ""
        } else if forceMusic {
            gateNote = ", force-all-audio"
        } else {
            gateNote = ", gate: \(useHeuristic ? "heuristic" : "ced")"
        }
        let videoNote = media.hasVideo
            ? ", video: \(videoOpts.resolutionKey)/\(videoOpts.preset)/crf\(videoOpts.crf)"
            : ""
        let prefix = isResuming ? "Resuming" : "Compress"
        let taskTitle = "\(prefix) \(media.title) (\(inputs.count) item\(inputs.count == 1 ? "" : "s"), effort: \(effort.cliValue)\(videoNote)\(gateNote))"

        isRunning = true
        isCompressionTask = true
        isCancelled = false
        isPausing = false
        lastRunOutputURL = baseOut

        activeQueueInputs = inputs
        activeQueueIndex = startIndex
        activeQueueBaseOut = baseOut
        activeQueueMedia = media
        activeQueueEffort = effort
        activeQueueVideoOpts = videoOpts
        activeQueueUseHeuristic = useHeuristic
        activeQueueForceMusic = forceMusic

        initRunLogFile(repo: repo, preserve: isResuming)
        resetLogsForNewRun(taskTitle: taskTitle, preserveLogs: isResuming)
        if isResuming {
            appendNormal("\n=== \(taskTitle) (from item \(startIndex + 1)/\(inputs.count)) ===\n", color: .systemBlue)
            appendNormal("Output: \(baseOut.path) (completed sub-files will be skipped)\n\n")
        } else {
            appendNormal("=== \(taskTitle) ===\n")
            appendNormal("Output: \(baseOut.path)\n\n")
        }
        updateUIState()

        let venvPython = repo.appendingPathComponent(".venv/bin/python").path
        if !FileManager.default.isExecutableFile(atPath: venvPython) {
            activeCommandSummary = "build.sh (first-run environment setup)"
            activeStage = "Installing / verifying environment…"
            activeItems = ["build.sh"]
            activeItemIsPlaceholder = false
            setStatus("First run: setting up environment (build.sh)…")
            appendNormal(timestampPrefix() + "Environment not ready — running build.sh first…\n")
            refreshRunningView()
            updateTabTitles()
            runner.run(
                executablePath: "/bin/bash",
                arguments: [repo.appendingPathComponent("build.sh").path],
                workingDirectory: repo,
                onOutput: { [weak self] text in self?.ingestProcessOutput(text) },
                onFinish: { [weak self] code in
                    guard let self else { return }
                    self.flushLineBuffer()
                    self.activeItems = []
                    if self.isPausing {
                        self.finishPaused()
                    } else if self.isCancelled {
                        self.finishRun(statusText: "Stopped", isError: false)
                    } else if code != 0 {
                        self.appendFailure("build.sh failed with exit code \(code)\n")
                        self.finishRun(statusText: "Setup failed (build.sh exit \(code))", isError: true)
                    } else {
                        self.appendNormal("\n")
                        self.runInputQueue(index: startIndex, inputs: inputs, baseOut: baseOut, media: media, effort: effort, videoOpts: videoOpts, useHeuristic: useHeuristic, forceMusic: forceMusic, repo: repo, failures: 0)
                    }
                }
            )
            return
        }

        runInputQueue(index: startIndex, inputs: inputs, baseOut: baseOut, media: media, effort: effort, videoOpts: videoOpts, useHeuristic: useHeuristic, forceMusic: forceMusic, repo: repo, failures: 0)
    }

    private func runInputQueue(
        index: Int,
        inputs: [URL],
        baseOut: URL,
        media: MediaChoice,
        effort: EffortChoice,
        videoOpts: VideoOptions,
        useHeuristic: Bool,
        forceMusic: Bool,
        repo: URL,
        failures: Int
    ) {
        activeQueueIndex = index

        if isPausing {
            finishPaused()
            return
        }
        if isCancelled {
            finishRun(statusText: "Stopped", isError: false)
            return
        }
        if index >= inputs.count {
            clearPausedTask()
            if failures == 0 && failureCount == 0 {
                appendNormal("\n=== Done (\(inputs.count)/\(inputs.count) succeeded) ===\n", color: .systemGreen)
                finishRun(statusText: "Done — \(inputs.count)/\(inputs.count) succeeded", isError: false)
            } else {
                let totalFail = max(failures, failureCount)
                appendNormal("\n=== Finished with \(totalFail) failure(s) ===\n", color: .systemRed)
                finishRun(statusText: "Finished with \(totalFail) failure(s)", isError: true)
            }
            return
        }

        let item = inputs[index]
        let itemIsDir = isDirectory(item)
        let targetOut: URL
        if inputs.count > 1 && itemIsDir {
            targetOut = baseOut.appendingPathComponent(item.lastPathComponent)
        } else {
            targetOut = baseOut
        }

        activeCommandSummary = "[\(index + 1)/\(inputs.count)] \(item.lastPathComponent)"
        activeStage = "Scanning \(item.lastPathComponent)…"
        activeItems = [item.lastPathComponent]
        activeItemIsPlaceholder = true
        setStatus("Processing \(index + 1)/\(inputs.count): \(item.lastPathComponent)…")
        appendNormal(timestampPrefix() + "[\(index + 1)/\(inputs.count)] \(item.path)\n")
        refreshRunningView()
        updateTabTitles()

        let venvCLI = repo.appendingPathComponent(".venv/bin/audioconvert").path
        let useDirectCLI = FileManager.default.isExecutableFile(atPath: venvCLI)
        var cliArgs = [
            "convert", item.path,
            "--media", media.cliValue,
            "--effort", effort.cliValue,
            "-o", targetOut.path,
            "-v",
        ]
        if media.hasVideo {
            cliArgs.append(contentsOf: [
                "--video-resolution", videoOpts.resolutionKey,
                "--video-preset", videoOpts.preset,
                "--video-crf", "\(videoOpts.crf)",
                "--video-audio-bitrate", videoOpts.audioBitrate,
                "--video-max-part-minutes", "\(videoOpts.maxPartMinutes)",
                "--video-scale-mode", videoOpts.scaleMode,
                "--video-profile", videoOpts.profile,
                "--video-threads", "\(videoOpts.threadsPerWorker)",
                videoOpts.burnSubtitles ? "--video-subtitles" : "--no-video-subtitles",
            ])
            if media == .video {
                cliArgs.append(contentsOf: ["-j", "\(videoOpts.workers)"])
            }
            if videoOpts.overwrite {
                cliArgs.append("--overwrite")
            }
        }
        if useHeuristic {
            cliArgs.append(contentsOf: ["--classifier", "heuristic"])
        }
        if forceMusic {
            cliArgs.append("--force-music")
        }
        let shouldRecurse = itemIsDir && (!media.hasVideo || videoOpts.recursive)
        if shouldRecurse {
            cliArgs.append("-r")
        }

        let execPath: String
        let execArgs: [String]
        if useDirectCLI {
            execPath = venvCLI
            execArgs = cliArgs
        } else {
            execPath = "/usr/bin/env"
            execArgs = ["uv", "run", "--no-sync", "--project", repo.path, "audioconvert"] + cliArgs
        }
        let cmdLine = ([execPath] + execArgs).joined(separator: " ")
        writeToRunLogFile("\n$ \(cmdLine)\n")
        appendNormal("$ \(cmdLine)\n", color: .secondaryLabelColor)

        let failuresBeforeItem = failureCount
        runner.run(
            executablePath: execPath,
            arguments: execArgs,
            workingDirectory: repo,
            onOutput: { [weak self] text in self?.ingestProcessOutput(text) },
            onFinish: { [weak self] code in
                guard let self else { return }
                self.flushLineBuffer()
                self.activeItems = []
                if self.isPausing {
                    self.saveCurrentTaskAsPaused()
                    self.finishPaused()
                    return
                }
                if self.isCancelled {
                    self.finishRun(statusText: "Stopped", isError: false)
                    return
                }
                let nextFailures = failures + (code == 0 ? 0 : 1)
                if code != 0 && self.failureCount == failuresBeforeItem {
                    let msg = "Item failed (\(item.lastPathComponent)) — exit code \(code)\n"
                    self.appendNormal(self.timestampPrefix() + msg, color: .systemRed)
                    self.appendFailure(msg)
                }
                self.appendNormal("\n")
                self.runInputQueue(
                    index: index + 1,
                    inputs: inputs,
                    baseOut: baseOut,
                    media: media,
                    effort: effort,
                    videoOpts: videoOpts,
                    useHeuristic: useHeuristic,
                    forceMusic: forceMusic,
                    repo: repo,
                    failures: nextFailures
                )
            }
        )
    }

    // MARK: - Debug (build.sh + test.sh)

    @objc private func runDebug() {
        guard !isRunning else { return }
        guard let repo = resolveRepoRoot() else {
            setStatus("Compresi repository not found", isError: true)
            return
        }

        isRunning = true
        isCompressionTask = false
        isCancelled = false
        isPausing = false
        initRunLogFile(repo: repo, preserve: false)
        resetLogsForNewRun(taskTitle: "Debug (build.sh + test.sh)")
        updateUIState()

        activeCommandSummary = "[1/2] build.sh"
        activeStage = "Running build.sh…"
        activeItems = ["build.sh"]
        activeItemIsPlaceholder = false
        setStatus("Debug [1/2]: Running build.sh…")
        appendNormal("=== [1/2] Running build.sh ===\n")
        refreshRunningView()
        updateTabTitles()

        runner.run(
            executablePath: "/bin/bash",
            arguments: [repo.appendingPathComponent("build.sh").path],
            workingDirectory: repo,
            onOutput: { [weak self] text in self?.ingestProcessOutput(text) },
            onFinish: { [weak self] buildCode in
                guard let self else { return }
                self.flushLineBuffer()
                self.activeItems = []
                if self.isCancelled {
                    self.finishRun(statusText: "Debug stopped", isError: false)
                    return
                }
                if buildCode != 0 {
                    let msg = "build.sh failed (exit \(buildCode))\n"
                    self.appendNormal("\n=== \(msg)", color: .systemRed)
                    self.appendFailure(msg)
                    self.finishRun(statusText: "Debug failed: build.sh (exit \(buildCode))", isError: true)
                    return
                }

                self.activeCommandSummary = "[2/2] test.sh"
                self.activeStage = "Running test.sh…"
                self.activeItems = ["test.sh"]
                self.activeItemIsPlaceholder = false
                self.setStatus("Debug [2/2]: Running test.sh…")
                self.appendNormal("\n=== [2/2] Running test.sh ===\n")
                self.refreshRunningView()
                self.updateTabTitles()

                self.runner.run(
                    executablePath: "/bin/bash",
                    arguments: [repo.appendingPathComponent("test.sh").path],
                    workingDirectory: repo,
                    onOutput: { [weak self] text in self?.ingestProcessOutput(text) },
                    onFinish: { [weak self] testCode in
                        guard let self else { return }
                        self.flushLineBuffer()
                        self.activeItems = []
                        if self.isCancelled {
                            self.finishRun(statusText: "Debug stopped", isError: false)
                        } else if testCode == 0 {
                            self.appendNormal("\n=== Debug passed (build.sh + test.sh) ===\n", color: .systemGreen)
                            self.finishRun(statusText: "Debug passed (build.sh + test.sh)", isError: false)
                        } else {
                            let msg = "test.sh failed (exit \(testCode))\n"
                            self.appendNormal("\n=== \(msg)", color: .systemRed)
                            self.appendFailure(msg)
                            self.finishRun(statusText: "Debug failed: test.sh (exit \(testCode))", isError: true)
                        }
                    }
                )
            }
        )
    }

    private func finishPaused() {
        isRunning = false
        isCompressionTask = false
        isPausing = false
        stopElapsedTimer()
        activeItems = []
        setStatus("Paused — click Resume anytime (even after closing Compresi)")
        refreshRunningView()
        updateTabTitles()
        logTabs.selectTabViewItem(runningTabItem)
        updateUIState()
    }

    private func finishRun(statusText: String, isError: Bool) {
        isRunning = false
        isCompressionTask = false
        isPausing = false
        stopElapsedTimer()
        let elapsed = runStartDate.map { formatElapsed(Date().timeIntervalSince($0)) } ?? "00:00"
        lastRunSummaryLine = "\(statusText) (\(elapsed))"
        activeItems = []
        setStatus(statusText, isError: isError)
        refreshRunningView()
        updateTabTitles()
        if failureCount > 0 {
            logTabs.selectTabViewItem(failuresTabItem)
        } else {
            logTabs.selectTabViewItem(normalTabItem)
        }
        updateUIState()
    }

    func windowWillClose(_ notification: Notification) {
        if isRunning && isCompressionTask && !isCancelled {
            isPausing = true
            saveCurrentTaskAsPaused()
        }
        stopElapsedTimer()
        runner.cancel()
    }
}

// MARK: - App Delegate

final class AppDelegate: NSObject, NSApplicationDelegate {
    private var controller: CompresiWindowController?

    func applicationDidFinishLaunching(_ notification: Notification) {
        if let iconURL = Bundle.main.url(forResource: "AppIcon", withExtension: "icns"),
           let icon = NSImage(contentsOf: iconURL) {
            NSApp.applicationIconImage = icon
        }
        setupMenus()
        let controller = CompresiWindowController()
        self.controller = controller
        controller.showWindow(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        true
    }

    private func setupMenus() {
        let mainMenu = NSMenu()

        let appMenuItem = NSMenuItem()
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "About Compresi", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(.separator())
        appMenu.addItem(withTitle: "Quit Compresi", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appMenuItem.submenu = appMenu
        mainMenu.addItem(appMenuItem)

        let editMenuItem = NSMenuItem()
        let editMenu = NSMenu(title: "Edit")
        editMenu.addItem(withTitle: "Copy", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "Select All", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editMenuItem.submenu = editMenu
        mainMenu.addItem(editMenuItem)

        NSApp.mainMenu = mainMenu
    }
}

// MARK: - Entry Point

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
