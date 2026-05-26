import streamlit as st
import requests
from datetime import datetime
import sys
import os
import pandas as pd

# Add parent directory to path for imports
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config.settings import settings

# Page configuration
st.set_page_config(
    page_title="AI Loan Approval System",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS (Dark mode compatible)
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #60A5FA;
        text-align: center;
        padding: 1rem 0;
    }
    .sub-header {
        font-size: 1.2rem;
        color: #94A3B8;
        text-align: center;
        padding-bottom: 2rem;
    }
    .success-box {
        background-color: #064E3B;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #10B981;
    }
    .warning-box {
        background-color: #78350F;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #F59E0B;
    }
    .error-box {
        background-color: #7F1D1D;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #EF4444;
    }
</style>
""", unsafe_allow_html=True)

# Header
st.markdown('<div class="main-header">🏦 AI Loan Approval System</div>', unsafe_allow_html=True)
st.markdown('<div class="sub-header">Multi-Agent AI for Intelligent Loan Decision Making</div>', unsafe_allow_html=True)

# Initialize session state
if 'submitted' not in st.session_state:
    st.session_state.submitted = False
if 'result' not in st.session_state:
    st.session_state.result = None

# Create tabs
tab1, tab2 = st.tabs(["📝 New Application", "📚 Application History"])

# Tab 1: New Application
with tab1:
    col1, col2 = st.columns([1, 1])

    with col1:
        st.subheader("📝 Loan Application Form")

        with st.form("loan_application_form"):
            st.markdown("**Applicant Information**")
            applicant_id = st.text_input("Applicant ID*", placeholder="e.g., APP001")
            age = st.number_input("Age*", min_value=18, max_value=100, value=30)
            location = st.text_input("Location*", placeholder="e.g., New York, NY")

            st.markdown("---")

            st.markdown("**Financial Information**")
            income = st.number_input("Annual Income ($)*", min_value=0, value=50000, step=1000)
            employment_type = st.selectbox(
                "Employment Type*",
                ["salaried", "self_employed", "contract", "unemployed"]
            )
            credit_score = st.number_input("Credit Score*", min_value=300, max_value=850, value=700)
            existing_liabilities = st.number_input("Existing Annual Liabilities ($)", min_value=0, value=0, step=1000)

            st.markdown("---")

            st.markdown("**Loan Details**")
            loan_amount = st.number_input("Loan Amount ($)*", min_value=0, value=25000, step=1000)
            loan_tenure_months = st.number_input("Loan Tenure (months)*", min_value=1, max_value=360, value=60)

            submitted = st.form_submit_button("🚀 Submit Application", use_container_width=True)

            if submitted:
                if not applicant_id or not location:
                    st.error("Please fill in all required fields marked with *")
                else:
                    application_data = {
                        "applicant_id": applicant_id,
                        "age": age,
                        "income": float(income),
                        "employment_type": employment_type,
                        "credit_score": credit_score,
                        "loan_amount": float(loan_amount),
                        "loan_tenure_months": loan_tenure_months,
                        "existing_liabilities": float(existing_liabilities),
                        "location": location,
                        "application_timestamp": datetime.now().isoformat()
                    }

                    with st.spinner("🔄 Processing your application through AI agents..."):
                        try:
                            response = requests.post(
                                f"{settings.microservice_url}/api/v1/loan-application",
                                json=application_data,
                                timeout=60
                            )

                            if response.status_code == 200:
                                st.session_state.result = response.json()
                                st.session_state.submitted = True
                                st.rerun()
                            else:
                                st.error(f"Error: {response.json().get('detail', 'Unknown error')}")

                        except requests.exceptions.RequestException as e:
                            st.error(f"Failed to connect to microservice: {str(e)}")
                            st.info("Make sure the microservice is running on port 8000")

    with col2:
        st.subheader("📊 Decision Result")

        if st.session_state.submitted and st.session_state.result:
            result = st.session_state.result
            classification = result.get("classification")

            if classification == "Approved":
                st.markdown('<div class="success-box"><h2 style="color: #10B981;">✅ Loan Approved!</h2></div>', unsafe_allow_html=True)
            elif classification == "Rejected":
                st.markdown('<div class="error-box"><h2 style="color: #EF4444;">❌ Loan Rejected</h2></div>', unsafe_allow_html=True)
            else:
                st.markdown('<div class="warning-box"><h2 style="color: #F59E0B;">⚠️ Manual Review Required</h2></div>', unsafe_allow_html=True)

            st.markdown("---")

            col_a, col_b, col_c = st.columns(3)
            with col_a:
                st.metric("Risk Score", f"{result.get('risk_score', 0):.1f}/100")
            with col_b:
                st.metric("Confidence", f"{result.get('confidence_level', 0):.1f}%")
            with col_c:
                st.metric("Case ID", result.get('case_id', 'N/A'))

            st.markdown("---")

            st.markdown("**📋 Explanation**")
            st.info(result.get('explanation', 'No explanation provided'))

            st.markdown("**🔑 Key Decision Factors**")
            factors = result.get('key_decision_factors', [])
            for i, factor in enumerate(factors, 1):
                st.write(f"{i}. {factor}")

            with st.expander("🔍 View Detailed Analysis"):
                if 'profile_analysis' in result and result['profile_analysis']:
                    st.markdown("**Applicant Profile Analysis**")
                    profile = result['profile_analysis']
                    st.write(f"- Income Stability Score: {profile.get('income_stability_score', 0)}/100")
                    st.write(f"- Employment Risk: {profile.get('employment_risk', 'N/A')}")
                    st.write(f"- {profile.get('credit_history_summary', 'N/A')}")
                    st.write(f"- Application Complete: {'✅' if profile.get('application_completeness') else '❌'}")

                st.markdown("---")

                if 'risk_analysis' in result and result['risk_analysis']:
                    st.markdown("**Financial Risk Analysis**")
                    risk = result['risk_analysis']
                    st.write(f"- Debt-to-Income Ratio: {risk.get('debt_to_income_ratio', 0):.1f}%")
                    st.write(f"- Credit Risk Level: {risk.get('credit_score_risk_level', 'N/A')}")
                    st.write(f"- Loan Amount Risk: {risk.get('loan_amount_risk', 'N/A')}")
                    st.write(f"- Anomaly Detected: {'⚠️ Yes' if risk.get('anomaly_detected') else '✅ No'}")
                    if risk.get('anomaly_details'):
                        st.write(f"  - Details: {risk['anomaly_details']}")

                st.markdown("---")

                if 'compliance_action' in result and result['compliance_action']:
                    st.markdown("**Compliance & Actions**")
                    compliance = result['compliance_action']
                    st.write(f"- Action Taken: {compliance.get('action_taken', 'N/A')}")
                    st.write(f"- Notification Sent: {'✅' if compliance.get('notification_sent') else '❌'}")
                    st.write(f"- Timestamp: {compliance.get('timestamp', 'N/A')}")

            if st.button("🔄 Submit Another Application", use_container_width=True):
                st.session_state.submitted = False
                st.session_state.result = None
                st.rerun()

        else:
            st.info("👈 Fill out the application form on the left and click 'Submit Application' to get started.")
            st.markdown("---")
            st.markdown("**🤖 System Information**")
            st.write("This AI-powered system uses:")
            st.write("- **4 Specialized Agents**: Profile Analysis, Risk Assessment, Decision Making, Compliance")
            st.write("- **LangGraph Orchestration**: Coordinated multi-agent workflow")
            st.write("- **Claude Sonnet 4.6**: Advanced AI for intelligent decision synthesis")
            st.write("- **Real-time Processing**: Instant loan decisions with explainability")

# Tab 2: Application History
with tab2:
    st.subheader("📚 Previous Application History")

    col_filter1, col_filter2, col_filter3 = st.columns([2, 2, 1])

    with col_filter1:
        search_applicant = st.text_input("🔍 Search by Applicant ID", placeholder="e.g., APP001")

    with col_filter2:
        filter_decision = st.selectbox(
            "Filter by Decision",
            ["All", "Approved", "Rejected", "Requires Manual Review"]
        )

    with col_filter3:
        st.write("")
        if st.button("🔄 Refresh", use_container_width=True):
            st.rerun()

    try:
        with st.spinner("Loading application history..."):
            response = requests.get(
                f"{settings.microservice_url}/api/v1/history",
                params={"limit": 100},
                timeout=10
            )

            if response.status_code == 200:
                data = response.json()
                applications = data.get('applications', [])

                if search_applicant:
                    applications = [app for app in applications if search_applicant.lower() in app.get('applicant_id', '').lower()]

                if filter_decision != "All":
                    applications = [app for app in applications if app.get('classification') == filter_decision]

                if applications:
                    st.success(f"📊 Found {len(applications)} application(s)")

                    for i, app in enumerate(applications):
                        with st.container():
                            classification = app.get('classification', 'Unknown')
                            icon = "✅" if classification == "Approved" else ("❌" if classification == "Rejected" else "⚠️")

                            col1, col2, col3, col4 = st.columns([2, 2, 2, 1])

                            with col1:
                                st.markdown(f"**{icon} {classification}**")
                                st.caption(f"Case: {app.get('case_id', 'N/A')}")

                            with col2:
                                st.metric("Applicant", app.get('applicant_id', 'N/A'))
                                ts = app.get('timestamp', 'N/A')
                                st.caption(f"Time: {str(ts)[:19]}")

                            with col3:
                                st.metric("Risk Score", f"{app.get('risk_score', 0):.1f}/100")
                                st.metric("Confidence", f"{app.get('confidence_level', 0):.1f}%")

                            with col4:
                                st.metric("Loan", f"${app.get('loan_amount', 0):,.0f}")
                                st.metric("Credit", app.get('credit_score', 'N/A'))

                            with st.expander("View Details"):
                                st.markdown("**📋 Explanation**")
                                st.write(app.get('explanation', 'No explanation provided'))
                                st.markdown("**🔑 Key Decision Factors**")
                                for j, factor in enumerate(app.get('key_decision_factors', []), 1):
                                    st.write(f"{j}. {factor}")
                                st.markdown("**💰 Financial Information**")
                                c1, c2 = st.columns(2)
                                with c1:
                                    st.write(f"- Income: ${app.get('income', 0):,.0f}")
                                    st.write(f"- Loan: ${app.get('loan_amount', 0):,.0f}")
                                with c2:
                                    st.write(f"- Credit Score: {app.get('credit_score', 'N/A')}")
                                    st.write(f"- Risk Score: {app.get('risk_score', 0):.1f}/100")

                            st.markdown("---")

                    if st.button("📥 Export to CSV"):
                        import pandas as pd
                        df = pd.DataFrame(applications)
                        csv = df.to_csv(index=False)
                        st.download_button(
                            label="Download CSV",
                            data=csv,
                            file_name=f"loan_applications_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                            mime="text/csv"
                        )
                else:
                    st.info("No applications found. Submit some applications first!")
            else:
                st.warning("⚠️ History not yet available. Submit applications first!")

    except requests.exceptions.RequestException:
        st.error("Could not connect to microservice. Make sure it is running on port 8000.")
    except Exception:
        st.warning("⚠️ History feature unavailable. Submit applications using the New Application tab.")

# Footer
st.markdown("---")
st.markdown(
    "<div style='text-align: center; color: #64748B;'>"
    "© 2026 AI Loan Approval System | Powered by Multi-Agent AI & Claude"
    "</div>",
    unsafe_allow_html=True
)
