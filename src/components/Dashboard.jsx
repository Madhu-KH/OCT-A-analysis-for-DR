import React, { useState, useEffect } from 'react';
import { useAuth } from '../App';
import Header from './Header';
import Sidebar from './Sidebar';
import Profile from './Profile';
import Analysis from './Analysis';

const Dashboard = () => {
  const [activeSection, setActiveSection] = useState('profile');
  const [selectedPatient, setSelectedPatient] = useState(null);
  const [patients, setPatients] = useState([]);
  const { user } = useAuth();

  const showSection = (section) => {
    setActiveSection(section);
  };

  const handlePatientSelect = (patient) => {
    setSelectedPatient(patient);
    console.log('Dashboard - Patient selected:', patient);
  };

  const refreshPatients = (updatedPatients) => {
    setPatients(updatedPatients);
    
    // Auto-select first patient if none selected and patients exist
    if (!selectedPatient && updatedPatients.length > 0) {
      setSelectedPatient(updatedPatients[0]);
    }
  };

  const renderContent = () => {
    switch (activeSection) {
      case 'profile':
        return (
          <Profile 
            selectedPatient={selectedPatient}
            onPatientSelect={handlePatientSelect}
            onPatientsUpdate={refreshPatients}
          />
        );
      case 'analysis':
        return (
          <Analysis 
            selectedPatient={selectedPatient}
            onPatientSelect={handlePatientSelect}
            patients={patients}
          />
        );
      default:
        return (
          <Profile 
            selectedPatient={selectedPatient}
            onPatientSelect={handlePatientSelect}
            onPatientsUpdate={refreshPatients}
          />
        );
    }
  };

  return (
    <div className="dashboard">
      <div className="container">
        <Header selectedPatient={selectedPatient} />
        
        <div className="dashboard-content">
          <Sidebar 
            activeSection={activeSection} 
            onSectionChange={showSection}
            selectedPatient={selectedPatient}
          />
          
          <div className="main-content">
            {renderContent()}
          </div>
        </div>
      </div>

      <style jsx>{`
        .dashboard {
          min-height: 100vh;
          background: linear-gradient(135deg, rgba(187, 225, 250, 0.1) 0%, rgba(240, 248, 255, 0.8) 100%);
        }

        .container {
          max-width: 100%;
          margin: 0 auto;
        }

        .dashboard-content {
          display: flex;
          min-height: calc(100vh - 80px);
        }

        .main-content {
          flex: 1;
          padding: 20px;
          background: white;
          margin: 20px;
          border-radius: 15px;
          box-shadow: 0 4px 20px rgba(0,0,0,0.08);
          border: 2px solid #bbe1fa;
        }

        @media (max-width: 768px) {
          .dashboard-content {
            flex-direction: column;
          }
          
          .main-content {
            margin: 10px;
            padding: 15px;
          }
        }
      `}</style>
    </div>
  );
};

export default Dashboard;