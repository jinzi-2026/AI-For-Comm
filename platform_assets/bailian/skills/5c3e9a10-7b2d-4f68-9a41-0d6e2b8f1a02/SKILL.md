---
name: verilog-selfcheck-testbench
description: 可被流水线自动判定的 Verilog 自检 testbench 写法。当需要为 Verilog 设计写 testbench、让仿真结果能被机器判定通过/失败时启用：规定时钟复位、无竞争激励、期望值比较、RESULT 结论行、看门狗与 $finish。
---

# Verilog 自检 testbench 规范

## 何时使用
给任何 Verilog 设计配 testbench 时。目标：仿真输出里**有且只有一行明确结论**，让脚本能判通过/失败，而不是靠人看波形。

## 结论行（必须逐字一致）
- 全部通过：`RESULT: PASS`
- 有失败：`RESULT: FAIL errors=<n>`
- 单项不符时另打一行 `MISMATCH <信号> exp=<期望> got=<实际> t=<时间>`
这些关键字是流水线判定的依据，不要改写成别的措辞。

## 结构要求
1. 模块名以 `tb_` 开头，文件头 ``` `timescale 1ns/1ps ```，只用 Verilog-2001 语法（不要 class、断言、约束随机）。
2. 时钟：`initial clk = 0; always #5 clk = ~clk;`
3. 复位：**在 initial 块里赋值**（`initial begin rst_n = 0; ... #1 rst_n = 1; end`），不要写 `reg rst_n = 0;` 这种声明式初始化——它不产生 x→0 的跳变，异步复位的寄存器会一直是不定态。复位至少保持 2~3 个时钟。
4. 无竞争：激励在 `@(negedge clk)` 驱动，比较在 `@(posedge clk)` 之后 `#1` 采样。
5. 比较一律用 `!==`（能抓出 x/z），不要用 `!=`。
6. 期望值来源：写一个简单的行为参考模型，或查表；不要把被测设计的输出直接当期望。
7. 看门狗：`initial begin #100000; $display("RESULT: FAIL timeout"); $finish; end`
8. 结尾必须有 `$finish`，否则 vvp 不会退出。
9. 输出精简：只打印 MISMATCH 与结论行，总输出别超过 40 行。

## 覆盖点
复位后的初值；典型数据；边界（最大/最小值、满/空、溢出、回绕）；背靠背连续操作；复位中途再次复位。

## 骨架
```verilog
`timescale 1ns/1ps
module tb_dut;
  reg clk, rst_n; integer err;
  initial clk = 0;
  always #5 clk = ~clk;
  initial begin rst_n = 0; err = 0; repeat (3) @(posedge clk); #1 rst_n = 1; end
  initial begin #100000; $display("RESULT: FAIL timeout"); $finish; end
  initial begin
    wait (rst_n === 1'b1);
    // 在 negedge 驱动激励；posedge 后 #1 比较：
    // if (dout !== exp) begin err = err + 1; $display("MISMATCH dout exp=%0d got=%0d t=%0t", exp, dout, $time); end
    if (err == 0) $display("RESULT: PASS"); else $display("RESULT: FAIL errors=%0d", err);
    $finish;
  end
endmodule
```
