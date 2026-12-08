---
name: multi-source-answer
description: Use this skill when a question needs more than one source - for example company data plus a policy document, or internal data plus public web information. It explains how to plan, call several tools and merge one clear answer.
---

# Multi-Source Answer Skill

## When to use
The question mixes data and rules, or internal and external information.
Example: "What is the refund policy and which orders were refunded?" needs documents AND database.

## Steps
1. Use the todo tool to write a short plan: which source answers which part.
2. Read the matching skill file for each source, then call its tools. Keep each search focused on that source's part.
3. Merge everything into ONE answer with a short section per source (Database / Documents / Web).
4. Name the source of every fact. If one source returned nothing, still answer from the others and say what is missing.

## Out of scope
If the question has nothing to do with company data, company documents or public web knowledge, or asks for harmful
or write actions, politely say it is outside what this assistant can do.
