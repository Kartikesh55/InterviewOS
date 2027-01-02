"""Run one batch per explicit opt-in. Never execute candidate source on the API host."""
import json
import re

import httpx

COMPILERS = {
    "java": "openjdk-jdk-22+36", "c": "gcc-head-c", "cpp": "gcc-head",
    "python": "cpython-3.13.18", "go": "go-1.22.8", "rust": "rust-1.100.0",
    "ruby": "ruby-4.0.2",
}


def program(language: str, code: str, cases: list[list[int]]) -> str:
    def values(row):
        return "{" + ",".join(map(str, row)) + "}"

    if language == "python":
        return code + f"\nfor row in {cases}:\n    print(solve(row))\n"
    if language == "ruby":
        return code + f"\n{cases}.each {{ |row| puts solve(row) }}\n"
    if language == "java":
        return ("import java.util.*;\nclass Main {\n" + code + """
public static void main(String[] args) {
    Scanner in = new Scanner(System.in);
    while (in.hasNextInt()) {
        int[] nums = new int[in.nextInt()];
        for (int i = 0; i < nums.length; i++) nums[i] = in.nextInt();
        System.out.println(solve(nums));
    }
}}""")
    if language == "cpp":
        return "#include <bits/stdc++.h>\nusing namespace std;\n" + code + """
int main() {
    int n;
    while (cin >> n) {
        vector<int> a(n);
        for (int &v : a) cin >> v;
        cout << solve(a) << endl;
    }
}"""
    if language == "c":
        calls = [f'{{ int a[]={values(row or [0])}; printf("%d\\n", solve(a,{len(row)})); }}' for row in cases]
        return "#include <stdio.h>\n#include <stdlib.h>\n#include <limits.h>\n" + code + "\nint main(void){\n" + "\n".join(calls) + "\n}"
    if language == "go":
        return 'package main\nimport "fmt"\n' + code + """
func main() {
    var n int
    for {
        if _, err := fmt.Scan(&n); err != nil { break }
        a := make([]int, n)
        for i := range a { fmt.Scan(&a[i]) }
        fmt.Println(solve(a))
    }
}"""
    if language == "rust":
        return code + """
fn main() {
    for line in std::io::stdin().lines() {
        let row = line.unwrap();
        let nums = row.split_whitespace().skip(1).map(|x| x.parse::<i32>().unwrap()).collect();
        println!("{}", solve(nums));
    }
}"""
    raise ValueError("Unsupported language")


def run_remote(language, code, cases):
    payload = dict(compiler=COMPILERS[language], code=program(language, code, cases), save=False)
    if language in ("java", "cpp", "rust", "go"):
        payload["stdin"] = "\n".join(" ".join(map(str, [len(row), *row])) for row in cases) + "\n"
    with httpx.stream("POST", "https://wandbox.org/api/compile.json", json=payload, timeout=90) as response:
        response.raise_for_status()
        body = bytearray()
        for chunk in response.iter_bytes():
            body.extend(chunk)
            if len(body) > 256000:
                return {"error": "Program output too large. Remove print statements."}
    data = json.loads(body)
    if str(data.get("status")) != "0" or data.get("signal"):
        error = data.get("compiler_error") or data.get("program_error") or data.get("signal")
        return {"error": str(error or "Compilation or execution failed.")[:1200]}
    lines = data["program_output"].strip().splitlines()
    if len(lines) != len(cases) or not all(re.fullmatch(r"-?\d{1,16}", v.strip()) for v in lines):
        return {"error": "Return one integer from solve. Remove extra print statements."}
    return {"outputs": [int(v) for v in lines]}
