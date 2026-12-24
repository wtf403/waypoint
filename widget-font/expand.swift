import Foundation
import CoreGraphics
struct Command: Codable {
    let op: String
    let points: [Double]
}
let data = FileHandle.standardInput.readDataToEndOfFile()
let input = try JSONDecoder().decode([[Command]].self, from: data)
var output = [[Command]]()
func point(_ p: [Double], _ i: Int) -> CGPoint {CGPoint(x: p[i], y: p[i+1])}
for commands in input {
    let path = CGMutablePath()
    for cmd in commands {
        let p = cmd.points
        switch cmd.op {
        case "M": path.move(to: point(p,0))
        case "L": path.addLine(to: point(p,0))
        case "C": path.addCurve(to: point(p,4),control1:point(p,0),control2:point(p,2))
        case "Z": path.closeSubpath()
        default: fatalError("unsupported source command")
        }
    }
    let stroked = path.copy(strokingWithWidth:18,lineCap:.round,lineJoin:.round,miterLimit:10)
    var outline = [Command]()
    stroked.applyWithBlock { ptr in
        let e = ptr.pointee
        let op: String
        let count: Int
        switch e.type {
        case .moveToPoint: op="M"; count=1
        case .addLineToPoint: op="L"; count=1
        case .addQuadCurveToPoint: op="Q"; count=2
        case .addCurveToPoint: op="C"; count=3
        case .closeSubpath: op="Z"; count=0
        @unknown default: fatalError("unknown CGPath element")
        }
        var p=[Double]()
        for i in 0..<count {p.append(Double(e.points[i].x));p.append(Double(e.points[i].y))}
        outline.append(Command(op:op,points:p))
    }
    output.append(outline)
}
FileHandle.standardOutput.write(try JSONEncoder().encode(output))
