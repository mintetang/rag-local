# Chat Quick Actions

Chat Quick Actions are permanent, general-purpose features available in Chat conversations. They are not limited to Phase 17.

## When they appear

After every successfully completed assistant answer, Chat shows these four actions:

- **Simplify for non-technical readers**
- **Practical business examples**
- **請用中文簡要說明**
- **請整理成中文簡報**

They apply to the preceding assistant answer. For example, a warehouse manager can simplify an explanation of search technology for a non-technical colleague, request examples involving warehouse KPIs and bottlenecks, or get a brief explanation in Traditional Chinese.

## Fixed prompts and intended behavior

### Simplify for non-technical readers

Fixed prompt:

> Please explain the previous answer in plain language. Use shorter sentences and familiar examples. Preserve the original meaning and important facts. Avoid unnecessary technical terminology.

This restates the previous answer in accessible language while preserving its meaning and important facts.

### Practical business examples

Fixed prompt:

> Based on the previous explanation, provide practical business examples relevant to warehouse operations and management. Include warehouse KPIs, automation, bottlenecks, material flow and management decisions where relevant. Clearly distinguish examples and recommendations from facts stated in the source document.

This connects the preceding explanation to warehouse operations and management, and distinguishes examples and recommendations from facts stated in source documents.

### 請用中文簡要說明

Fixed prompt:

> 請用繁體中文簡要說明上一則回答。
>
> 請使用自然、清楚、容易理解的中文，盡量以簡短句子和重點條列呈現。保留原回答的重要事實、數據、技術意義及必要條件，不要自行添加未經來源支持的資訊。避免不必要的專業術語；如必須使用，請簡單解釋。若原回答包含文件引用，請保留相關來源引用。

This gives a concise Traditional Chinese explanation, preserving important facts, necessary conditions, and relevant source citations without adding unsupported information.

### 請整理成中文簡報

Fixed prompt:

> 請根據目前對話中正在討論的主要文件，整理成一份精簡、完整的繁體中文管理簡報。
> 
> 來源優先順序：
> 1. 目前對話中引用或選取的文件是主要事實來源。
> 2. 目前對話脈絡可作為補充背景、簡報架構及管理需求。
> 3. 先前的 assistant 回答只能作為補充參考，不可作為唯一來源。
> 4. 如果無法識別主要文件，請先詢問使用者要使用哪份文件，不要自行選擇無關文件。
> 
> 簡報要求：
> 1. 使用自然、專業且容易理解的繁體中文。
> 2. 根據文件內容與複雜度決定合理的投影片數量，並以合乎邏輯的順序組織內容。
> 3. 每張投影片都必須包含標題、3–5 個重點、建議的視覺呈現方式及講者備註。
> 4. 保留文件的主要架構、核心訊息、重要結論、事實、數據、技術條件及限制。
> 5. 避免不必要的重複及過多細節。
> 6. 清楚區分來源文件中的事實、分析、管理建議及說明性例子。
> 7. 不可虛構或加入來源不支持的資訊。
> 8. 保留實際來源引用及 PDF 頁碼；不可猜測頁碼。
> 9. 明確指出證據或來源內容的限制。
> 10. 優先使用目前對話中的文件及既有內容，避免不必要的無關檢索。
> 
> 請直接輸出完整的繁體中文簡報內容，不要只提供一般摘要。

This is the general-purpose source-grounded management presentation prompt. It makes the current document primary, uses conversation history and earlier answers only as supplementary context, asks the user to identify the document when needed, and requires citations and explicit evidence limits.

## Submission and context

Each action reuses the existing Chat submission mechanism and is submitted as a normal Chat message. It uses the existing conversation context and preserves the conversation ID, selected document scope, and citation behavior. The resulting answer follows the regular Chat response flow.

The actions are disabled while Chat is busy or conversation history is loading. The existing submission guard also prevents overlapping or duplicate submissions.

## Phase 18.1 runtime validation

**Test document:** Green Warehouse KPIs.pdf

**Test sequence:**

1. The user requested a document summary.
2. The user clicked **請整理成中文簡報**.
3. Local RAG generated a complete five-slide Traditional Chinese presentation directly.

**Observed results:**

- Five slides were generated with a logical presentation structure.
- Each slide included 3–5 key points, a suggested visual presentation, and speaker notes.
- The source document was retained.
- No additional corrective prompt was needed.

**Evaluation score:** 90/100

**Status:** Functional test passed with minor quality observations.

**Quality observations:**

1. Some explanations should stay closer to the original source.
2. Use consistent warehouse terminology, preferably 「揀貨」 rather than 「採貨」.
3. Improve page-specific citation placement.

These observations record quality feedback only and do not authorize additional application changes.
