import streamlit as st
import pandas as pd
import google.generativeai as genai
from dotenv import load_dotenv
import os
from datetime import datetime
import time

# Load environment variables and configure Gemini API
load_dotenv()
genai.configure(api_key=os.getenv('GEMINI_API_KEY'))

@st.cache_resource
def initialize_model():
    return genai.GenerativeModel('gemini-1.5-flash')

@st.cache_data
def load_company_data():
    """Load and combine data from all 4 Excel sheets"""
    excel_file = 'C:\\Users\\rajpu\\Desktop\\Asmadiya_ChatBot\\company_data.xlsx'
    all_data = []
    
    for sheet_num in range(1, 5):
        try:
            df = pd.read_excel(excel_file, sheet_name=f'Sheet{sheet_num}')
            standardized_df = standardize_columns(df)
            if standardized_df is not None:
                all_data.append(standardized_df)
        except Exception:
            continue
    
    if all_data:
        return pd.concat(all_data, ignore_index=True)
    else:
        # Sample data for testing
        return pd.DataFrame({
            'Employee_Name': ['John Doe', 'Jane Smith', 'Mike Johnson', 'Sarah Wilson'],
            'Employee_ID': ['EMP001', 'EMP002', 'EMP003', 'EMP004'],
            'Blood_Group': ['A+', 'B+', 'O+', 'AB+'],
            'Photo_Shared': ['Yes', 'No', 'Yes', 'Yes']
        })

def standardize_columns(df):
    """Smart column detection and standardization"""
    if df.empty:
        return None
    
    columns_lower = [str(col).lower().strip() for col in df.columns]
    column_mapping = {}
    
    # Patterns for each required column
    patterns = {
        'Employee_Name': ['name', 'employee_name', 'emp_name', 'full_name'],
        'Employee_ID': ['id', 'employee_id', 'emp_id', 'empid'],
        'Blood_Group': ['blood', 'blood_group', 'bloodgroup', 'bg'],
        'Photo_Shared': ['photo', 'photo_shared', 'picture', 'image']
    }
    
    # Find matching columns
    for standard_name, pattern_list in patterns.items():
        for i, col in enumerate(columns_lower):
            if any(pattern in col for pattern in pattern_list) and standard_name not in column_mapping:
                column_mapping[standard_name] = df.columns[i]
                break
    
    # Fallback to positional mapping if needed
    if len(column_mapping) < 4 and len(df.columns) >= 4:
        column_mapping = {
            'Employee_Name': df.columns[0],
            'Employee_ID': df.columns[1],
            'Blood_Group': df.columns[2],
            'Photo_Shared': df.columns[3]
        }
    
    # Create standardized DataFrame
    try:
        return pd.DataFrame({std_name: df[orig_name] for std_name, orig_name in column_mapping.items()})
    except:
        return None

def search_employee_data(query, data):
    """Smart employee search with exact and partial matching"""
    if data.empty:
        return None
    
    # Clean the query - remove question words and normalize
    query_cleaned = query.lower().strip()
    
    # Remove common question words that might interfere with name matching
    question_words = ['who is', 'who was', 'tell me about', 'what about', 'info about', 'information about']
    for qw in question_words:
        if query_cleaned.startswith(qw):
            query_cleaned = query_cleaned.replace(qw, '').strip()
            break
    
    # Normalize spaces and case
    query_normalized = ' '.join(query_cleaned.split())
    exact_matches = []
    partial_matches = []
    
    for _, row in data.iterrows():
        name_normalized = ' '.join(str(row['Employee_Name']).lower().strip().split())
        emp_id_normalized = str(row['Employee_ID']).lower().strip()
        
        employee_info = {
            'Name': row['Employee_Name'],
            'ID': row['Employee_ID'],
            'Blood Group': row['Blood_Group'],
            'Photo Shared': row['Photo_Shared']
        }
        
        # Exact matches first (case-insensitive)
        if query_normalized == name_normalized or query_normalized == emp_id_normalized:
            exact_matches.append(employee_info)
            continue
        
        # Enhanced partial matching
        query_words = query_normalized.split()
        name_words = name_normalized.split()
        
        # For multi-word queries, check if all significant words match
        if len(query_words) >= 2 and len(name_words) >= 2:
            significant_query_words = [w for w in query_words if len(w) > 2]
            matches = 0
            
            for qw in significant_query_words:
                for nw in name_words:
                    # Check for exact word match or substring match
                    if qw == nw or (len(qw) > 3 and qw in nw) or (len(nw) > 3 and nw in qw):
                        matches += 1
                        break
            
            # If most significant words match, consider it a match
            if matches >= len(significant_query_words):
                partial_matches.append(employee_info)
        
        # Single word matching (for first name or last name searches)
        elif len(query_words) == 1 and len(query_words[0]) > 2:
            query_word = query_words[0]
            if any(query_word == nw or (len(query_word) > 3 and query_word in nw) 
                   for nw in name_words):
                partial_matches.append(employee_info)
    
    return exact_matches if exact_matches else partial_matches[:3]

def get_friendly_response(user_input, company_data):
    """Generate appropriate response based on user input"""
    model = initialize_model()
    
    # Handle greetings
    if any(greeting in user_input.lower() for greeting in ['hello', 'hi', 'hey', 'good morning', 'good afternoon', 'good evening']):
        return "Hello my friend! How's it going there? How have you been? I'm here to help you with any questions about Asmadiya Technologies employees or anything else you'd like to know! 😊"
    
    # Search for employees
    employee_results = search_employee_data(user_input, company_data)
    
    if employee_results:
        if len(employee_results) == 1:
            emp = employee_results[0]
            return f"Here's the information for **{emp['Name']}**:\n\n• **Name:** {emp['Name']}\n• **ID:** {emp['ID']}\n• **Blood Group:** {emp['Blood Group']}\n• **Photo Shared:** {emp['Photo Shared']}"
        else:
            response = f"I found {len(employee_results)} employees matching your search:\n\n"
            for i, emp in enumerate(employee_results, 1):
                response += f"**Employee {i}:**\n• **Name:** {emp['Name']}\n• **ID:** {emp['ID']}\n• **Blood Group:** {emp['Blood Group']}\n• **Photo Shared:** {emp['Photo Shared']}\n\n"
            return response + "💡 *Try being more specific with the full name for exact results.*"
    
    # For non-employee queries, use Gemini API
    return get_gemini_response(user_input, model)

def get_gemini_response(user_input, model):
    """Get response from Gemini API with rate limiting"""
    try:
        # Rate limiting for free tier
        if 'last_api_call' not in st.session_state:
            st.session_state.last_api_call = 0
        
        time_since_last_call = time.time() - st.session_state.last_api_call
        if time_since_last_call < 12:
            wait_time = 12 - time_since_last_call
            st.info(f"⏳ Please wait {wait_time:.1f} seconds due to API rate limits...")
            time.sleep(wait_time)
        
        # Check if asking about a person not in company
        if is_person_query(user_input):
            prompt = f"The user is asking about a person who is not an Asmadiya Technologies employee: {user_input}\n\nProvide brief, helpful information if this is a publicly known person, or politely explain if not. Keep it concise and friendly."
            response = model.generate_content(prompt)
            st.session_state.last_api_call = time.time()
            return f"This person is not an Asmadiya Technologies employee. Here's what I can tell you:\n\n{response.text}"
        
        # General queries
        prompt = f"You are a helpful assistant for Asmadiya Technologies. Provide a clear, concise, and friendly response to: {user_input}\n\nKeep it short and conversational."
        response = model.generate_content(prompt)
        st.session_state.last_api_call = time.time()
        return response.text
    
    except Exception as e:
        if "quota" in str(e).lower() or "rate" in str(e).lower():
            return "⚠️ I've reached the daily API limit. Please try again later, or ask me about our employees!"
        return "I'm sorry, I encountered an issue. Please try again later."

def is_person_query(query):
    """Check if query is asking about a person"""
    person_indicators = ['who is', 'who was', 'tell me about', 'what about', 'info about']
    query_lower = query.lower()
    
    has_indicator = any(indicator in query_lower for indicator in person_indicators)
    words = query.strip().split()
    looks_like_name = (len(words) >= 2 and 
                      all(word.replace('-', '').replace("'", "").isalpha() 
                          for word in words if len(word) > 1))
    
    return has_indicator or looks_like_name

def main():
    # Page setup
    st.set_page_config(page_title="Asmadiya Technologies Chatbot", page_icon="🤖", layout="wide")
    
    # Custom styling
    st.markdown("""
    <style>
    .main-header {
        background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
        padding: 1rem; border-radius: 10px; color: white; text-align: center; margin-bottom: 2rem;
    }
    </style>
    """, unsafe_allow_html=True)
    
    # Header
    st.markdown("""
    <div class="main-header">
        <h1>🤖 Asmadiya Technologies Chatbot</h1>
        <p>Your friendly assistant for employee information and general queries</p>
    </div>
    """, unsafe_allow_html=True)
    
    # Load company data
    company_data = load_company_data()
    
    # Initialize chat history
    if "messages" not in st.session_state:
        st.session_state.messages = []
    
    # Sidebar
    with st.sidebar:
        st.markdown("### 💼 Features")
        st.info("• Employee information lookup\n• General questions & assistance\n• Friendly conversation")
        
        st.markdown("### 🔑 API Status")
        st.success("✅ Gemini 1.5 Flash\n• Free tier active\n• 1,500 requests/day")
        
        if st.button("🗑️ Clear Chat History"):
            st.session_state.messages = []
            st.rerun()
    
    # Main chat interface
    col1, col2 = st.columns([3, 1])
    
    with col1:
        # Display chat messages
        for message in st.session_state.messages:
            if message["role"] == "user":
                st.markdown(f"**You:** {message['content']} *{message['timestamp']}*")
            else:
                st.markdown(f"**Chatbot:** {message['content']}")
                st.markdown(f"*{message['timestamp']}*")
            st.markdown("---")
        
        # Chat input
        user_input = st.chat_input("Type your message here...")
        
        if user_input:
            timestamp = datetime.now().strftime("%H:%M:%S")
            
            # Add user message
            st.session_state.messages.append({
                "role": "user",
                "content": user_input,
                "timestamp": timestamp
            })
            
            # Generate and add bot response
            with st.spinner("Thinking..."):
                response = get_friendly_response(user_input, company_data)
            
            st.session_state.messages.append({
                "role": "assistant",
                "content": response,
                "timestamp": datetime.now().strftime("%H:%M:%S")
            })
            
            st.rerun()
    
    with col2:
        st.markdown("### 🔍 Quick Queries")
        sample_queries = ["Hello", "Show me John Doe", "What is AI?", "Tell me about our team"]
        
        for query in sample_queries:
            if st.button(f"💬 {query}", key=query):
                timestamp = datetime.now().strftime("%H:%M:%S")
                st.session_state.messages.extend([
                    {"role": "user", "content": query, "timestamp": timestamp},
                    {"role": "assistant", "content": get_friendly_response(query, company_data), 
                     "timestamp": datetime.now().strftime("%H:%M:%S")}
                ])
                st.rerun()
        
        # Debug section - show first few employees for reference
        st.markdown("### 👥 Sample Employees")
        if not company_data.empty:
            for i, row in company_data.head(3).iterrows():
                st.text(f"• {row['Employee_Name']}")
        else:
            st.text("No employee data loaded")

if __name__ == "__main__":
    main()