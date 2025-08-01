import React, { useState, useEffect } from 'react';
import axios from 'axios';
import { useNotification } from '../App';

const PatientSelector = ({ selectedPatient, onPatientSelect, patients: propPatients }) => {
  const [patients, setPatients] = useState(propPatients || []);
  const [loading, setLoading] = useState(false);
  const [showDropdown, setShowDropdown] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const { showNotification } = useNotification();

  useEffect(() => {
    if (propPatients) {
      setPatients(propPatients);
    } else {
      fetchPatients();
    }
  }, [propPatients]);

  const fetchPatients = async () => {
    setLoading(true);
    try {
      const response = await axios.get('/patients', {
        params: { limit: 50 }
      });
      
      if (response.data.success) {
        setPatients(response.data.data);
        
        // Auto-select first patient if none selected and patients exist
        if (!selectedPatient && response.data.data.length > 0) {
          onPatientSelect(response.data.data[0]);
        }
      }
    } catch (error) {
      console.error('Error fetching patients:', error);
      showNotification('Failed to load patients. Please check if the server is running.', 'error');
    } finally {
      setLoading(false);
    }
  };

  const formatPatientDisplay = (patient) => {
    const age = patient.date_of_birth 
      ? new Date().getFullYear() - new Date(patient.date_of_birth).getFullYear()
      : patient.age || 'Unknown';
    
    const gender = patient.gender ? ` • ${patient.gender}` : '';
    const condition = patient.medical_condition || patient.medicalCondition;
    const conditionText = condition ? ` • ${condition}` : '';
    const patientId = patient.patient_id_number || patient.patientIdNumber || patient.id;
    const idText = patientId ? ` (ID: ${patientId})` : '';
    
    return {
      name: `${patient.first_name || patient.firstName} ${patient.last_name || patient.lastName}`,
      details: `Age: ${age}${gender}${conditionText}${idText}`,
      fullDisplay: `${patient.first_name || patient.firstName} ${patient.last_name || patient.lastName} - Age: ${age}${gender}${conditionText}${idText}`
    };
  };

  const handlePatientSelect = (patient) => {
    onPatientSelect(patient);
    setShowDropdown(false);
    showNotification(`Selected patient: ${formatPatientDisplay(patient).name}`, 'success');
  };

  const createNewPatient = () => {
    showNotification('Please create a new patient in the Patient Management section first', 'info');
    setShowDropdown(false);
  };

  const filteredPatients = patients.filter(patient => {
    const searchLower = searchTerm.toLowerCase();
    const name = `${patient.first_name || patient.firstName} ${patient.last_name || patient.lastName}`.toLowerCase();
    const id = (patient.patient_id_number || patient.patientIdNumber || patient.id || '').toString().toLowerCase();
    const condition = (patient.medical_condition || patient.medicalCondition || '').toLowerCase();
    
    return name.includes(searchLower) || id.includes(searchLower) || condition.includes(searchLower);
  });

  return (
    <div className="patient-selector">
      <div className="selector-header">
        <h3>👤 Select Patient for DR Analysis</h3>
        <p>Choose the patient whose OCT-A and biomarker data will be analyzed for diabetic retinopathy</p>
      </div>

      {/* Patient Count Display */}
      <div className="patient-stats">
        <span className="stat-item">
          📊 Total Patients: <strong>{patients.length}</strong>
        </span>
        {selectedPatient && (
          <span className="stat-item selected-badge">
            ✅ Patient Selected
          </span>
        )}
      </div>

      <div className="patient-dropdown-container">
        <div 
          className={`patient-dropdown-trigger ${showDropdown ? 'active' : ''} ${selectedPatient ? 'has-selection' : ''}`}
          onClick={() => setShowDropdown(!showDropdown)}
        >
          {selectedPatient ? (
            <div className="selected-patient">
              <div className="patient-avatar">
                {(selectedPatient.first_name || selectedPatient.firstName || 'U').charAt(0)}
                {(selectedPatient.last_name || selectedPatient.lastName || 'N').charAt(0)}
              </div>
              <div className="patient-info">
                <div className="patient-name">
                  {formatPatientDisplay(selectedPatient).name}
                </div>
                <div className="patient-details">
                  {formatPatientDisplay(selectedPatient).details}
                </div>
              </div>
            </div>
          ) : (
            <div className="no-selection">
              <div className="placeholder-icon">👤</div>
              <div className="placeholder-text">Select a patient for analysis...</div>
            </div>
          )}
          <div className="dropdown-arrow">
            {showDropdown ? '▲' : '▼'}
          </div>
        </div>

        {showDropdown && (
          <div className="patient-dropdown-menu">
            {/* Search within dropdown */}
            <div className="dropdown-search">
              <input
                type="text"
                placeholder="Search patients..."
                value={searchTerm}
                onChange={(e) => setSearchTerm(e.target.value)}
                className="search-input"
                onClick={(e) => e.stopPropagation()}
              />
            </div>

            <div className="patients-list">
              {loading ? (
                <div className="loading-item">
                  <div className="loading-spinner"></div>
                  Loading patients...
                </div>
              ) : filteredPatients.length === 0 ? (
                <div className="no-patients">
                  <div className="no-patients-icon">👥</div>
                  <div className="no-patients-text">
                    {searchTerm ? 'No patients match your search' : 'No patients found'}
                  </div>
                  {!searchTerm && (
                    <button 
                      className="create-patient-btn"
                      onClick={createNewPatient}
                    >
                      + Create New Patient
                    </button>
                  )}
                </div>
              ) : (
                filteredPatients.map((patient) => {
                  const formatted = formatPatientDisplay(patient);
                  const isSelected = selectedPatient?.id === patient.id;
                  
                  return (
                    <div
                      key={patient.id}
                      className={`patient-option ${isSelected ? 'selected' : ''}`}
                      onClick={() => handlePatientSelect(patient)}
                    >
                      <div className="patient-option-avatar">
                        {(patient.first_name || patient.firstName || 'U').charAt(0)}
                        {(patient.last_name || patient.lastName || 'N').charAt(0)}
                      </div>
                      <div className="patient-option-info">
                        <div className="patient-option-name">
                          {formatted.name}
                        </div>
                        <div className="patient-option-details">
                          {formatted.details}
                        </div>
                        <div className="patient-condition">
                          {patient.medical_condition || patient.medicalCondition || 'No condition specified'}
                        </div>
                      </div>
                      {isSelected && <div className="selected-indicator">✓</div>}
                    </div>
                  );
                })
              )}
            </div>
          </div>
        )}
      </div>

      {selectedPatient && (
        <div className="selected-patient-summary">
          <div className="summary-header">
            
            <div className="summary-title">Ready for DR Analysis:</div>
          </div>
          <div className="summary-content">
            <div className="summary-patient-name">
              <strong>{formatPatientDisplay(selectedPatient).name}</strong>
            </div>
            <div className="summary-patient-details">
              {formatPatientDisplay(selectedPatient).details}
            </div>
            <div className="summary-next-step">
              Upload OCT-A images and biomarker data to begin analysis
            </div>
          </div>
        </div>
      )}

      <style jsx>{`
        .patient-selector {
          background: linear-gradient(135deg, #f8f9fa 0%, #e9ecef 100%);
          border: 2px solid #dee2e6;
          border-radius: 15px;
          padding: 25px;
          margin-bottom: 30px;
          box-shadow: 0 4px 15px rgba(0,0,0,0.08);
        }

        .selector-header h3 {
          margin: 0 0 8px 0;
          color: #2c5282;
          font-size: 20px;
          font-weight: 700;
        }

        .selector-header p {
          margin: 0 0 20px 0;
          color: #666;
          font-size: 14px;
          line-height: 1.5;
        }

        .patient-stats {
          display: flex;
          gap: 15px;
          margin-bottom: 20px;
          flex-wrap: wrap;
        }

        .stat-item {
          background: white;
          border: 1px solid #e0e0e0;
          border-radius: 20px;
          padding: 8px 16px;
          font-size: 13px;
          color: #495057;
        }

        .selected-badge {
          background: #d4edda;
          border-color: #c3e6cb;
          color: #155724;
          font-weight: 600;
        }

        .patient-dropdown-container {
          position: relative;
        }

        .patient-dropdown-trigger {
          background: white;
          border: 2px solid #dee2e6;
          border-radius: 12px;
          padding: 20px;
          cursor: pointer;
          display: flex;
          justify-content: space-between;
          align-items: center;
          min-height: 70px;
          transition: all 0.3s ease;
          box-shadow: 0 2px 8px rgba(0,0,0,0.05);
        }

        .patient-dropdown-trigger:hover {
          border-color: #667eea;
          box-shadow: 0 4px 12px rgba(102, 126, 234, 0.15);
        }

        .patient-dropdown-trigger.active {
          border-color: #667eea;
          box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
        }

        .patient-dropdown-trigger.has-selection {
          border-color: #28a745;
          background: linear-gradient(135deg, #f8fff9 0%, #f1f8f1 100%);
        }

        .selected-patient {
          flex: 1;
          display: flex;
          align-items: center;
          gap: 15px;
        }

        .patient-avatar {
          width: 45px;
          height: 45px;
          border-radius: 50%;
          background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
          color: white;
          display: flex;
          align-items: center;
          justify-content: center;
          font-weight: bold;
          font-size: 16px;
          border: 2px solid white;
          box-shadow: 0 2px 8px rgba(0,0,0,0.15);
        }

        .patient-info {
          flex: 1;
        }

        .patient-name {
          font-weight: 700;
          font-size: 16px;
          color: #2c5282;
          margin-bottom: 4px;
        }

        .patient-details {
          font-size: 14px;
          color: #666;
          line-height: 1.4;
        }

        .no-selection {
          flex: 1;
          display: flex;
          align-items: center;
          gap: 12px;
        }

        .placeholder-icon {
          font-size: 24px;
          opacity: 0.5;
        }

        .placeholder-text {
          color: #999;
          font-style: italic;
          font-size: 16px;
        }

        .dropdown-arrow {
          color: #667eea;
          font-weight: bold;
          font-size: 16px;
          margin-left: 15px;
          transition: transform 0.2s ease;
        }

        .patient-dropdown-trigger.active .dropdown-arrow {
          transform: rotate(180deg);
        }

        .patient-dropdown-menu {
          position: absolute;
          top: 100%;
          left: 0;
          right: 0;
          background: white;
          border: 2px solid #dee2e6;
          border-radius: 12px;
          box-shadow: 0 8px 25px rgba(0,0,0,0.15);
          max-height: 400px;
          overflow: hidden;
          z-index: 1000;
          margin-top: 8px;
        }

        .dropdown-search {
          padding: 15px;
          border-bottom: 1px solid #f0f0f0;
          background: #fafafa;
        }

        .search-input {
          width: 100%;
          padding: 10px 15px;
          border: 1px solid #ddd;
          border-radius: 8px;
          font-size: 14px;
          transition: border-color 0.2s ease;
        }

        .search-input:focus {
          outline: none;
          border-color: #667eea;
          box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
        }

        .patients-list {
          max-height: 300px;
          overflow-y: auto;
        }

        .loading-item {
          padding: 30px 20px;
          text-align: center;
          color: #666;
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 10px;
        }

        .loading-spinner {
          width: 20px;
          height: 20px;
          border: 2px solid #f3f3f3;
          border-top: 2px solid #667eea;
          border-radius: 50%;
          animation: spin 1s linear infinite;
        }

        @keyframes spin {
          0% { transform: rotate(0deg); }
          100% { transform: rotate(360deg); }
        }

        .no-patients {
          padding: 40px 20px;
          text-align: center;
        }

        .no-patients-icon {
          font-size: 48px;
          margin-bottom: 15px;
          opacity: 0.5;
        }

        .no-patients-text {
          color: #666;
          margin-bottom: 20px;
          font-size: 16px;
        }

        .create-patient-btn {
          background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
          color: white;
          border: none;
          padding: 12px 24px;
          border-radius: 8px;
          cursor: pointer;
          font-size: 14px;
          font-weight: 600;
          transition: all 0.2s ease;
        }

        .create-patient-btn:hover {
          transform: translateY(-2px);
          box-shadow: 0 4px 15px rgba(102, 126, 234, 0.3);
        }

        .patient-option {
          padding: 15px 20px;
          border-bottom: 1px solid #f0f0f0;
          cursor: pointer;
          display: flex;
          align-items: center;
          gap: 15px;
          transition: all 0.2s ease;
        }

        .patient-option:hover {
          background-color: #f8f9fa;
        }

        .patient-option.selected {
          background: linear-gradient(135deg, #e8f5e8 0%, #f1f8e9 100%);
          border-left: 4px solid #28a745;
        }

        .patient-option:last-child {
          border-bottom: none;
        }

        .patient-option-avatar {
          width: 40px;
          height: 40px;
          border-radius: 50%;
          background: linear-gradient(135deg, #6c757d 0%, #495057 100%);
          color: white;
          display: flex;
          align-items: center;
          justify-content: center;
          font-weight: bold;
          font-size: 14px;
          flex-shrink: 0;
        }

        .patient-option.selected .patient-option-avatar {
          background: linear-gradient(135deg, #28a745 0%, #20c997 100%);
        }

        .patient-option-info {
          flex: 1;
        }

        .patient-option-name {
          font-weight: 600;
          color: #2c5282;
          margin-bottom: 4px;
          font-size: 15px;
        }

        .patient-option-details {
          font-size: 13px;
          color: #666;
          margin-bottom: 4px;
        }

        .patient-condition {
          font-size: 12px;
          background: #e9ecef;
          color: #495057;
          padding: 2px 8px;
          border-radius: 10px;
          display: inline-block;
        }

        .patient-option.selected .patient-condition {
          background: #d4edda;
          color: #155724;
        }

        .selected-indicator {
          color: #28a745;
          font-weight: bold;
          font-size: 20px;
          flex-shrink: 0;
        }

        .selected-patient-summary {
          margin-top: 20px;
          padding: 20px;
          background: linear-gradient(135deg, #d4edda 0%, #c3e6cb 100%);
          border: 2px solid #28a745;
          border-radius: 12px;
          box-shadow: 0 4px 15px rgba(40, 167, 69, 0.15);
        }

        .summary-header {
          display: flex;
          align-items: center;
          gap: 10px;
          margin-bottom: 12px;
        }

        .summary-icon {
          font-size: 24px;
        }

        .summary-title {
          font-weight: 700;
          color: #155724;
          font-size: 16px;
        }

        .summary-patient-name {
          color: #155724;
          font-size: 18px;
          margin-bottom: 6px;
        }

        .summary-patient-details {
          color: #0f5132;
          font-size: 14px;
          margin-bottom: 10px;
        }

        .summary-next-step {
          color: #0f5132;
          font-size: 13px;
          font-style: italic;
          padding: 8px 12px;
          background: rgba(255, 255, 255, 0.5);
          border-radius: 6px;
        }

        @media (max-width: 768px) {
          .patient-selector {
            padding: 20px;
          }
          
          .patient-stats {
            flex-direction: column;
            gap: 10px;
          }
          
          .selected-patient {
            flex-direction: column;
            align-items: flex-start;
            gap: 10px;
          }
          
          .patient-dropdown-trigger {
            min-height: auto;
            padding: 15px;
          }
        }
      `}</style>
    </div>
  );
};

export default PatientSelector;