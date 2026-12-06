# SV-AGEIS

## Project Overview
**SV-AGEIS** monitors live camera feeds for safety incidents such as falls and physical altercations, and sends alerts to operators for review.

## How It Works: The Data Flow
The system operates on a continuous pipeline of observation, analysis, and escalation:

1. **Observation (Data Source):** Surveillance cameras across various mapped locations feed live video streams to a centralized control room. 
2. **Metric Extraction:** The system extracts real-time environmental and demographic metrics from the video feeds and logs them alongside timestamp and location data.
3. **Dynamic Evaluation:** Current metrics are continuously compared against a dynamically adjusting "danger threshold" to identify anomalies.
4. **Event Classification:** If thresholds are exceeded, the system packages the data into an "event," categorizes the type of emergency, and assigns a severity level.
5. **Human Validation & Routing:** High-risk alerts are sent to a human control center with the relevant camera feeds. Once validated, the system routes the alert directly to the appropriate emergency services based on the location cluster.

## Core Intelligence Modules
The system relies on five distinct analytical stages to process information safely and accurately:

* **Video Stream Processor:** The "eyes" of the system. It analyzes raw video to extract key data points without making final judgments. Metrics include crowd size, gender distribution, and lighting conditions (dark to well-lit). *(Note: This module may include facial recognition capabilities, though this is subject to strict privacy and legal compliance reviews).*
* **Threshold Definer:** The "context" engine. It uses historical data, the time of day, and the specific location to continuously calculate dynamic risk percentages. It understands what a "normal" baseline looks like for different areas at different times.
* **Event Detector:** The "tripwire." It constantly compares the live metrics from the Stream Processor against the acceptable baselines set by the Threshold Definer to flag potential incidents.
* **Event Classifier:** The "assessor." Once an event is detected, this module categorizes it (e.g., medical emergency, riot, criminal activity) and assigns a threat-level color code:
  * 🟡 **Yellow Alert:** Low chance of escalation.
  * 🟠 **Orange Alert:** Moderate risk.
  * 🔴 **Red Alert:** High severity, immediate action required.
* **Alert Routing:** The "dispatcher." It ensures a "human-in-the-loop" approach. It bundles the alert details and live video feed for human verification at a control center, ensuring emergency services are only deployed for genuine, validated crises.

## Privacy & Ethical Considerations
As this system processes real-time surveillance footage and extracts human metrics, it is designed with an awareness of privacy concerns. Features such as facial recognition and demographic analysis require careful legal compliance and ethical oversight to ensure they are deployed responsibly and legally within the target jurisdiction.
