---
name: verilog-rtl-coding-guide
description: 可综合 Verilog RTL 设计规范与交付前自查清单。当需要编写、修改或评审用于 FPGA/ASIC 的 Verilog 模块（计数器、FSM、FIFO、握手、跨时钟域）时启用，覆盖时序/组合写法、位宽、复位、状态机、跨时钟域、常见错误。
---

# Verilog RTL 编码规范（可综合）

## 何时使用
写或改任何要进综合的 Verilog 设计模块之前先读一遍；评审别人代码时按"自查清单"逐条核。

## 硬规则
1. **时序块**：`always @(posedge clk or negedge rst_n)`（异步复位）或 `always @(posedge clk)`（同步复位），全工程只选一种；寄存器只用非阻塞 `<=`。
2. **组合块**：`always @*` 里只用阻塞 `=`；块开头先给所有输出赋默认值，`case` 必带 `default`，`if` 必带 `else`，否则综合出锁存器。
3. **单驱动**：一个信号只能在一个 `always`（或一个 `assign`）里被赋值。
4. **复位**：统一 `rst_n` 低有效；每个有状态的寄存器都要在复位分支里赋初值；设计模块里不写 `initial`、`#延时`、`$display`（不可综合，初值靠复位）。
5. **位宽显式**：常量带位宽（`4'd3`，不要裸 `3`）；加法要算进位就用宽一位的中间量；有符号与无符号不混比较；不依赖隐式截断或扩展。
6. **参数化**：`parameter W = 8`，派生量用 `localparam`；地址宽度用 `$clog2(DEPTH)`（DEPTH≥2）。
7. **状态机三段式**：状态寄存器 / 次态组合逻辑 / 输出（尽量寄存输出）；状态用 `localparam` 编码，`default` 回到 IDLE。
8. **跨时钟域**：单比特用两级同步器；多比特不得直接采样，用握手或格雷码异步 FIFO；复位用"异步复位、同步释放"。
9. **valid/ready 握手**：valid 一旦拉高，在 ready 之前不得撤销、数据保持不变；组合路径过长就加寄存器切片。
10. **FIFO**：指针多留 1 位区分满/空，满/空只由指针比较得出，写满不写、读空不读。

## 交付前自查清单
- [ ] 有无意外锁存器（组合块是否所有分支都赋值）
- [ ] 阻塞/非阻塞是否用反
- [ ] 位宽是否一致，有无隐式截断
- [ ] 有无多驱动、组合环路
- [ ] 所有寄存器是否在复位里赋值
- [ ] `case` 是否有 `default`
- [ ] 端口声明与例化端口是否一一对应

## 骨架
```verilog
module cnt #(parameter W = 8) (input clk, input rst_n, input en, output reg [W-1:0] q);
  always @(posedge clk or negedge rst_n)
    if (!rst_n)  q <= {W{1'b0}};
    else if (en) q <= q + 1'b1;
endmodule
```

## 范围提醒
只写课题需要的最小模块；不要顺手扩写与子问题无关的系统级架构、资源估算或定点误差全面分析。
