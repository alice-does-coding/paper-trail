// Prints the text in each image, one form feed after each. Runs on this Mac only.
import Foundation
import ImageIO
import Vision

for path in CommandLine.arguments.dropFirst() {
    guard let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else {
        FileHandle.standardError.write("cannot read image: \(path)\n".data(using: .utf8)!)
        exit(1)
    }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = true
    do {
        try VNImageRequestHandler(cgImage: image, options: [:]).perform([request])
    } catch {
        FileHandle.standardError.write("text recognition failed: \(error)\n".data(using: .utf8)!)
        exit(1)
    }
    for line in request.results ?? [] {
        if let best = line.topCandidates(1).first { print(best.string) }
    }
    print("\u{0C}", terminator: "")
}
