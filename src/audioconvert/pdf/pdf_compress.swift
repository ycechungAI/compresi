import Foundation
import PDFKit
import Quartz

func fail(_ message: String, code: Int32) -> Never {
    fputs("ERROR:\(message)\n", stderr)
    exit(code)
}

guard CommandLine.arguments.count == 6 else {
    fail("usage: pdf_compress <input> <output> <quality> <max_dpi> <max_px>", code: 1)
}

let inputURL = URL(fileURLWithPath: CommandLine.arguments[1])
let outputURL = URL(fileURLWithPath: CommandLine.arguments[2])
let quality = Double(CommandLine.arguments[3]) ?? 0.55
let maxDPI = Int(CommandLine.arguments[4]) ?? 150
let maxPx = Int(CommandLine.arguments[5]) ?? 1800

guard let doc = PDFDocument(url: inputURL) else {
    fail("not_pdf", code: 2)
}

if doc.isLocked {
    fail("encrypted", code: 3)
}

let expectedPages = doc.pageCount
guard expectedPages > 0 else {
    fail("empty_pdf", code: 2)
}

let fm = FileManager.default
let tmpDir = outputURL.deletingLastPathComponent()
let prefix = UUID().uuidString

var candidates: [(strategy: String, url: URL, size: Int)] = []

func tryCandidate(_ strategy: String, writeBlock: (URL) -> Bool) {
    let url = tmpDir.appendingPathComponent("\(prefix)_\(strategy).pdf")
    if writeBlock(url),
       let check = PDFDocument(url: url),
       check.pageCount == expectedPages,
       let attrs = try? fm.attributesOfItem(atPath: url.path),
       let size = (attrs[.size] as? NSNumber)?.intValue,
       size > 0
    {
        candidates.append((strategy, url, size))
    } else {
        try? fm.removeItem(at: url)
    }
}

let filterProps: [String: Any] = [
    "Domains": ["Applications": true, "Printing": true],
    "FilterData": [
        "ColorSettings": [
            "ImageSettings": [
                "Compression Quality": quality,
                "ImageCompression": "ImageJPEGCompress",
                "ImageScaleSettings": [
                    "ImageResolution": maxDPI,
                    "ImageSizeMax": maxPx,
                    "ImageScaleInterpolate": true,
                ],
            ]
        ]
    ],
    "FilterType": 1,
    "Name": "CompresiPDF",
]

if let qf = QuartzFilter(properties: filterProps) {
    tryCandidate("quartz_jpeg") { url in
        doc.write(to: url, withOptions: [PDFDocumentWriteOption(rawValue: "QuartzFilter"): qf])
    }
}

tryCandidate("pdfkit_screen") { url in
    doc.write(
        to: url,
        withOptions: [
            .saveImagesAsJPEGOption: true,
            .optimizeImagesForScreenOption: true,
        ]
    )
}

tryCandidate("pdfkit_resave") { url in
    doc.write(to: url)
}

guard let best = candidates.min(by: { $0.size < $1.size }) else {
    fail("write_failed", code: 4)
}

for cand in candidates where cand.url != best.url {
    try? fm.removeItem(at: cand.url)
}

do {
    if fm.fileExists(atPath: outputURL.path) {
        try fm.removeItem(at: outputURL)
    }
    try fm.moveItem(at: best.url, to: outputURL)
} catch {
    try? fm.removeItem(at: best.url)
    fail("move_failed: \(error.localizedDescription)", code: 4)
}

let payload = "{\"pages\":\(expectedPages),\"strategy\":\"\(best.strategy)\",\"out_bytes\":\(best.size)}\n"
print(payload, terminator: "")
