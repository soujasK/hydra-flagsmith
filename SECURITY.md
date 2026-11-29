# Security and evidence handling

The workbench binds to 127.0.0.1, checks the Host header, and rejects browser writes from other origins. Treat the server as a local development tool. The SQLite database persists synthetic workbench inputs and case data. Only synthetic workbench cases can be downloaded.

Capture accepts loopback only and disables redirects. It reads its server-side key from the shell environment. It prints only the classification, versions, and input digest. Each evaluation briefly writes the environment document into a private temporary directory for the SDK file handlers. The directory is removed on ordinary completion or exceptions. The smoke provisioning script writes disposable records only to localhost port 8000.

Run replay on trusted fixtures. A content digest detects edits and binds reproduction to a specific input. It provides no signature, authenticity guarantee, or proof of assertion authorship.
